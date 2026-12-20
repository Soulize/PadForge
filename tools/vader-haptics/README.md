# Replay DualSense haptic PCM into the Vader 5 Pro output path

Run this benchmark from a Git checkout with Python 3 and the .NET 10 SDK:

```sh
python tools/vader-haptics/compare.py --out waveform
python tools/vader-haptics/plot.py waveform --out waveform.png
```

The optional plot requires Matplotlib. Use `--wav path/to/recording.wav` to add your own uncompressed four-channel 48 kHz signed 16-bit recording, with speakers on the first two channels and haptics on the last two. `--original` and `--candidate` take Git revisions. Defaults are the original feature head `ced23ddf` and the working tree. Fetch the original feature head if it is absent from your checkout. Use `--interval 10` to compare both revisions at the same faster ordinary report interval, or `--assist` to enable high-band trigger assist for both.

The replay compiles the selected revisions' PCM publisher and reader, converter, channel mixer, calibration curves, LUTs, HID scheduler and report writer. It replaces device enumeration, the Windows HID sink and the wall-clock wait. The 1 ms poll and neutral per-device routing drive the production submit path. The CSVs contain the four final amplitude bytes as held on the virtual device and a flag for each actual report. Only the optional assist supplies trigger input for these PCM-only recordings.

The fixtures include soft and hard taps, a double tap, stereo events, decays, a left-only clip, a speaker-only preamble, a sustained tone truncated with and without a host output-stream close, a steady tone with delayed callbacks and 17 independent seeded validation events. The WAV files are written alongside the traces. Each callback is available at its replay timestamp. Both revisions receive the same input and clock. No phase, gain or latency is fitted. For each side, the signed input becomes a centered 3 ms RMS reference in 8-bit units. MAE and RMSE cover the reference activity plus a 12 ms guard on each side. Edges cross two native levels and match only like-direction edges within 12 ms. Missing and extra edges are reported separately. The final drive overrun is the time the grip command remains nonzero after the last active PCM sample. This benchmark measures command fidelity. Controller acceleration, firmware buffering, radio latency and physical braking require hardware measurements.
