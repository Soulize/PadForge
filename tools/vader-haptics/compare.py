"""Replay four-channel DualSense PCM through two Git revisions of the native Vader HID path."""
import argparse
import array
import csv
import math
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import wave

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ORIGINAL = "ced23ddf2e1a71badf60a8c5958708e7aeecfb65"
INPUT = "PadForge.App/Common/Input/"
RATE = 48000


def source(revision, path):
    if revision == "WORKTREE":
        return (ROOT / path).read_text(encoding="utf-8-sig")
    return subprocess.check_output(["git", "show", revision + ":" + path], cwd=ROOT).decode("utf-8-sig")


def between(text, begin, end):
    a = text.index(begin)
    return text[a:text.index(end, a)]


def build(revision, directory, dotnet):
    directory.mkdir()
    for name in ("Vader5ProHapticConverter", "Vader5ProFidelityCalibration", "FlydigiVader5ProHidWriter"):
        text = source(revision, INPUT + name + ".cs")
        if name == "FlydigiVader5ProHidWriter":
            wait = "Wake.WaitOne(waitMs);"
            if text.count(wait) != 1:
                raise RuntimeError("Expected the native HID worker's single OS wait")
            text = text.replace(wait, "Replay.WaitForTick(waitMs);")
        (directory / (name + ".cs")).write_text(text, encoding="utf-8")
    (directory / "LfeOutputState.cs").write_text(source(revision, "PadForge.Engine/Common/LfeOutputState.cs"), encoding="utf-8")
    # Compile the exact neutral PCM publisher, slot reader and freshness rules.
    # Their complete app classes also own Windows audio, WPF and driver handles.
    audio = source(revision, INPUT + "AudioPassthroughService.cs")
    fields = between(audio, "public double HapticMeanSquareL", "// Speaker-out resampler")
    pub = between(audio, "internal static void FollowPersonaHaptics(", "\n        }\n") + "\n        }"
    lifecycle = ""
    if "internal static void SetVaderOutputStreaming(" in audio:
        lifecycle = between(audio, "internal static void SetVaderOutputStreaming(", "\n        }\n") + "\n        }"
    toggle = "SetVaderOutputStreaming(feed, on);" if lifecycle else ""
    slots = source(revision, INPUT + "InputManager.Step5.VirtualDevices.cs")
    read = between(slots, "internal long PersonaHapticLevel(", '        /// <summary><paramref name="raw"/>')
    if "private long PersonaHapticLevel(" in read:
        body = "long grip=PersonaHapticLevel(0, now, true, out long high); return (grip,high);"
    else:
        body = "return (PersonaHapticLevel(0,now,true), PersonaHapticHighBandLevel(0,now));"
    rumble = source(revision, INPUT + "PersonaHapticRumble.cs")
    follow = between(rumble, "internal const double TimeConstant", '        /// <summary>Layers a level onto')
    engine = source(revision, "PadForge.Engine/Haptics/HapticToneReducer.cs")
    silence = next(x.strip() for x in engine.splitlines() if "const float SilenceRms" in x)
    (directory / "CapturePath.cs").write_text(
        "using System.Threading; using PadForge.Engine.Common;\nnamespace PadForge.Engine.Haptics { internal static class HapticToneReducer { " +
        silence + " } }\nnamespace PadForge.Common.Input { internal static class PersonaHapticRumble { " + follow +
        " } internal static class AudioPassthroughService { internal sealed class PersonaFeed { public int HapL=2,HapR=3,SrcRate=48000; " +
        fields + " } " + pub + lifecycle + " internal static bool HasOutputStreamEvents => " +
        ("true;" if lifecycle else "false;") + " internal static void HostOutputStreaming(PersonaFeed feed, bool on) { " + toggle +
        " } } internal sealed class ProductionReader(AudioPassthroughService.PersonaFeed feed) { " +
        "const int MaxPads=1; readonly AudioPassthroughService.PersonaFeed[] _personaAudioFeeds={feed}; " +
        read + " public (long,long) Levels(long now) { " + body + " } } }", encoding="utf-8")
    shutil.copyfile(HERE / "Replay.cs", directory / "Replay.cs")
    (directory / "Replay.csproj").write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        '<TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings>'
        '<NuGetAudit>false</NuGetAudit></PropertyGroup></Project>', encoding="utf-8")
    subprocess.run([dotnet, "build", str(directory / "Replay.csproj"), "-c", "Release", "-v:q"], check=True)
    return directory / "bin/Release/net10.0/Replay.dll"


def fixture(name):
    # Absolute times in ms. The second clip varies phases, cue lengths, carrier
    # frequencies, amplitudes and stereo placement independently of the first.
    cues = [(28,32,500,.10,0), (61,65,500,.34,0), (69,73,500,.34,0),
            (97,98,500,.82,1), (121,143,160,.58,0), (162,189,670,.19,1),
            (214,275,124,.71,0), (239,311,360,.47,1)]
    if name == "holdout":
        rng = random.Random(61241)
        cues = []
        for i in range(17):
            a = 17 + i*19 + rng.randrange(6)
            cues.append((a, a+rng.choice((2,4,6,9,13)), rng.uniform(85,720),
                         rng.uniform(.035,.62), rng.randrange(2)))
    if name == "left-only":
        cues = [(31,37,118,.045,0),(65,72,850,.20,0),(91,108,240,.64,0),(141,209,95,.44,0)]
    duration = 370
    if name in ("abrupt-end","explicit-end"):
        duration = 72
        cues = [(12,72,200,26000/32767,0)]
    if name == "jittered-steady":
        duration = 220
        cues = [(24,194,200,.60,0)]
    samples = array.array("h", [0]) * (RATE*duration//1000*4)
    for frame in range(4*48,17*48):
        speaker = round(20000*math.sin(2*math.pi*650*frame/RATE))
        samples[frame*4] = speaker
        samples[frame*4+1] = -speaker
    for start, end, freq, amplitude, side in cues:
        for frame in range(start*48, end*48):
            dt = frame/48-start
            envelope = math.exp(-2.4*dt/(end-start)) if end-start > 35 and name not in ("abrupt-end","explicit-end","jittered-steady") else 1.
            phase = .41 if name == "holdout" else 0.
            v = amplitude*envelope*math.sin(2*math.pi*freq*dt/1000+phase)
            samples[frame*4+2+side] = round(32767*v)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes()


def read_wave(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype()) != (4,2,RATE,"NONE"):
            raise ValueError("Expected four-channel 48 kHz signed 16-bit little-endian PCM (speakers L/R, haptics L/R)")
        return wav.readframes(wav.getnframes())


def write_wave(path, pcm):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((4,2,RATE,0,"NONE","not compressed"))
        wav.writeframes(pcm)


def traces(path):
    with path.open() as f:
        return [{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]


def reference(pcm, count):
    samples = array.array("h")
    samples.frombytes(pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    result = []
    for side in range(2):
        signed = [s/32768 for s in samples[2+side::4]]
        energy = [0.]
        for s in signed:
            energy.append(energy[-1]+s*s)
        lim = len(signed)
        # Three-millisecond centered RMS. No lag fitting, amplitude fitting or per-clip normalization.
        env = [math.sqrt(max(0., energy[min(lim,48*t+72)]-energy[min(lim,max(0,48*t-72))])/144)
               for t in range(count)]
        result.append((signed,env))
    return result


def timing_error(ref, actual):
    # Match each reference edge to a same-direction output within 12 ms; missing and
    # extra edges remain counted instead of quietly dropping unmatched pulses.
    def edges(x):
        return [(i, x[i]>=2/255) for i in range(1,len(x)) if (x[i-1]>=2/255)!=(x[i]>=2/255)]
    actual_edges = edges(actual)
    errors = []
    missing = 0
    for at, rising in edges(ref):
        candidates = [(abs(t-at), i) for i,(t,r) in enumerate(actual_edges) if r==rising and abs(t-at)<=12]
        if candidates:
            delta,i = min(candidates)
            errors.append(delta)
            actual_edges.pop(i)
        else:
            missing+=1
    return errors, missing, len(actual_edges)


def metrics(pcm, data):
    ref = reference(pcm,len(data))
    abs_error, square_error, errors = [], [], []
    missing = extra = 0
    for k,(_,target) in enumerate(ref):
        y = [r[("grip_left","grip_right")[k]]/255 for r in data]
        # Same material-specific region for both revisions: active envelope plus a fixed
        # 12 ms guard either side, so sparse clips aren't dominated by common zeros.
        for i,v in enumerate(target):
            if max(target[max(0,i-12):i+13])>0.001:
                err = y[i]-v
                abs_error.append(abs(err))
                square_error.append(err*err)
        deltas, missed, additional = timing_error(target,y)
        errors.extend(deltas)
        missing+=missed
        extra+=additional
    # Compare the held real HID bytes with the final audible PCM sample, including
    # the extra post-input polling period. This catches a parked host with no zero buffer.
    source_end = max((i//48 + 1 for signed,_ in ref for i,v in enumerate(signed)
                      if abs(v) > .0015), default=0)
    output_end = max((r["ms"]+1 for r in data if r["grip_left"] or r["grip_right"]), default=0)
    return ((statistics.mean(abs_error)*255 if abs_error else 0),
            (math.sqrt(statistics.mean(square_error))*255 if square_error else 0),
            statistics.mean(errors) if errors else 0, missing,extra,sum(r["report"] for r in data), max(0,output_end-source_end))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--original",default=ORIGINAL); ap.add_argument("--candidate",default="WORKTREE")
    ap.add_argument("--dotnet",default="dotnet"); ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--wav",type=Path,help="Also replay your own four-channel s16le / 48 kHz recording.")
    ap.add_argument("--interval",type=int,choices=range(10,61),default=30)
    ap.add_argument("--assist",action="store_true",help="Enable high-band trigger assist on both revisions.")
    args = ap.parse_args(); out=args.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    inputs = [(n,fixture(n)) for n in ("reference","holdout","left-only","abrupt-end","explicit-end","jittered-steady")]
    if args.wav: inputs.append(("recorded",read_wave(args.wav)))
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        builds=[(n,build(rev,root/n,args.dotnet)) for n,rev in (("before",args.original),("after",args.candidate))]
        for name,pcm in inputs:
            write_wave(out/(name+".wav"),pcm)
            raw=root/"input.pcm"; raw.write_bytes(pcm)
            for callback in (4,8,12):
                for label,dll in builds:
                    path=out/f"{name}-{callback}ms-{label}.csv"
                    subprocess.run([args.dotnet,str(dll),str(raw),str(path),str(callback),
                                    str(args.interval),str(args.assist),name],check=True)
                    trace = traces(path)
                    first_haptic_ms = 12 if name in ("abrupt-end","explicit-end") else 17
                    if name == "jittered-steady" and any(not r["grip_left"] for r in trace[42:180]):
                        raise RuntimeError("Steady rumble dropped out under delayed callback delivery")
                    preamble = trace[:first_haptic_ms//callback*callback]
                    if name != "recorded" and any(any(r[k] for k in ("grip_left","grip_right","trigger_left","trigger_right")) for r in preamble):
                        raise RuntimeError("Speaker-only PCM leaked into a haptic motor")
                    if name == "left-only" and any(r["grip_right"] or r["trigger_right"] for r in trace):
                        raise RuntimeError("Left-only PCM leaked into a right motor")
                    rows.append((name,callback,label,*metrics(pcm,trace)))
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(("clip","callback_ms","revision","mae_hid_counts","rmse_hid_counts",
            "mean_matched_edge_error_ms","missing_edges","extra_edges","reports","last_drive_after_pcm_ms"));w.writerows(rows)
    for row in rows: print(row)


if __name__ == "__main__":
    main()
