using System.Globalization;
using PadForge.Common.Input;
using PadForge.Engine.Common;
using PadForge.Engine.Data;

// Only the OS boundary is substituted: one deterministic scheduler tick per
// millisecond, one identified HID collection, and a sink for actual output reports.
namespace PadForge.Engine.Data
{
    internal sealed class UserDevice
    {
        public object Device { get; } = new();
        public ushort VendorId => 0x37D7;
        public ushort ProdId => 0x2401;
        public Guid InstanceGuid { get; } = Guid.NewGuid();
    }
}
namespace PadForge.Engine
{
    internal static class SdlDiagLog { public static void WriteLine(string text) { } }
}
namespace PadForge.Common.Input
{
    internal sealed class VendorHidCollection { public string Path; public ushort VendorId, ProductId, UsagePage, Usage; }
    internal static class VendorHidRuntime
    {
        internal static IReadOnlyList<VendorHidCollection> Enumerate() => new[]
        {
            new VendorHidCollection { Path="waveform-sim", VendorId=0x37D7, ProductId=0x2401, UsagePage=0xFFA0, Usage=1 }
        };
    }
    internal static class RawHidOutput
    {
        internal static bool Write(string path, byte[] report) => Replay.Capture(report);
        internal static void ResetDevice(string path) { }
    }
    internal static class Replay
    {
        private static readonly AutoResetEvent Parked = new(false), Step = new(false);
        private static long _clock = 1000;
        private static readonly byte[] Levels = new byte[4];
        private static bool _wrote;
        public static void WaitForTick(int nominalWait)
        {
            Parked.Set();
            Step.WaitOne();
        }
        public static bool Capture(byte[] report)
        {
            if (report.Length != 33 || report[0] != 6 || report[3] != 0x12)
                throw new InvalidDataException("Unexpected HID output report");
            Array.Copy(report, 5, Levels, 0, 4);
            _wrote = true;
            return true;
        }
        internal static void Main(string[] args)
        {
            // PCM supplied by compare.py is already validated as 4 x s16le / 48 kHz.
            byte[] pcm = File.ReadAllBytes(args[0]);
            int callbackMs = int.Parse(args[2], CultureInfo.InvariantCulture);
            int interval = int.Parse(args[3], CultureInfo.InvariantCulture);
            bool assist = bool.Parse(args[4]);
            string fixture = args[5];
            var owner = new UserDevice();
            var feed = new AudioPassthroughService.PersonaFeed();
            var reader = new ProductionReader(feed);
            FlydigiVader5ProHidWriter.Clock = () => Interlocked.Read(ref _clock);
            FlydigiVader5ProHidWriter.SetOutputIntervalMs(interval);
            FlydigiVader5ProHidWriter.SetEnhancedHaptics(true);
#if PCM_ENVELOPE_RATE
            if (int.Parse(args[6], CultureInfo.InvariantCulture) > 0)
                FlydigiVader5ProHidWriter.SetPcmIntervalMs(int.Parse(args[6], CultureInfo.InvariantCulture));
#endif
            FlydigiVader5ProHidWriter.SetSpectralTriggerAssist(assist);
            FlydigiVader5ProHidWriter.SetEnabled(true);
            if (!Parked.WaitOne(5000)) throw new TimeoutException("HID worker did not start.");
            using var csv = new StreamWriter(args[1]);
            csv.WriteLine("ms,grip_left,grip_right,trigger_left,trigger_right,report");
            int length = (pcm.Length + 383) / 384;
            int nextChunk = 0;
            for (int ms = 0; ms < length + 105; ms++)
            {
                long now = 1000L + ms;
                Interlocked.Exchange(ref _clock, now);
                // Vary arrival independently of the sample timeline on the steady-tone
                // control. Every sixth callback arrives nearly one audio packet late.
                int jitter = fixture == "jittered-steady" ? (nextChunk / callbackMs % 6) switch
                {
                    1 => 1, 3 => Math.Min(3, callbackMs - 1), 5 => callbackMs - 1, _ => 0
                } : 0;
                int offset = nextChunk * 384;
                if (ms == nextChunk + jitter && offset < pcm.Length)
                {
                    AudioPassthroughService.FollowPersonaHaptics(feed,
                        pcm.AsSpan(offset, Math.Min(callbackMs * 384, pcm.Length - offset)), 8, now);
                    nextChunk += callbackMs;
                }
                if (fixture == "explicit-end" && ms == length)
                    AudioPassthroughService.HostOutputStreaming(feed, false);
                var (grip, high) = reader.Levels(now);
                // Default 100% gain, no game-, macro- or adaptive-trigger event.
                // The optional trigger assist uses the same 35% band scaling as ApplyForceFeedback.
                var demand = Vader5ProHapticMixer.Mix(LfeOutputState.Low(grip), LfeOutputState.High(grip),
                    0, 0, (ushort)(LfeOutputState.Low(high)*35/100), (ushort)(LfeOutputState.High(high)*35/100), assist);
                if (!FlydigiVader5ProHidWriter.Submit(owner, demand.GripLeft, demand.GripRight,
                    demand.TriggerLeft, demand.TriggerRight
#if PCM_ENVELOPE_RATE
                    , trackPcmEnvelope: (grip | high) != 0
#endif
                    )) throw new InvalidOperationException("Native output not claimed");
                _wrote = false;
                Step.Set();
                if (!Parked.WaitOne(5000)) throw new TimeoutException("HID worker stalled.");
                csv.WriteLine($"{ms},{Levels[0]},{Levels[1]},{Levels[2]},{Levels[3]},{(_wrote ? 1 : 0)}");
            }
            if (fixture == "explicit-end" && AudioPassthroughService.HasOutputStreamEvents)
            {
                // A callback racing just after the close must not retrigger the
                // motors. A fresh open accepts the very same active samples.
                long at = Interlocked.Read(ref _clock) + 1;
                var active = pcm.AsSpan(pcm.Length - callbackMs * 384);
                AudioPassthroughService.FollowPersonaHaptics(feed, active, 8, at);
                if (reader.Levels(at) != (0L, 0L))
                    throw new InvalidOperationException("Closed stream accepted stale haptics");
                AudioPassthroughService.HostOutputStreaming(feed, true);
                AudioPassthroughService.FollowPersonaHaptics(feed, active, 8, at + 1);
                if (reader.Levels(at + 1).Item1 == 0)
                    throw new InvalidOperationException("Reopened stream failed to resume haptics");
            }
        }
    }
}
