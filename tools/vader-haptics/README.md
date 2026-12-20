# Replay DualSense haptic PCM into the Vader 5 Pro output path

Run this benchmark from a Git checkout with Python 3 and the .NET 10 SDK:

```sh
python tools/vader-haptics/compare.py --out waveform
python tools/vader-haptics/plot.py waveform --out waveform.png
```

The optional plot requires Matplotlib. Use `--wav path/to/recording.wav` to add your own uncompressed four-channel 48 kHz signed 16-bit recording, with speakers on the first two channels and haptics on the last two. `--original` and `--candidate` take Git revisions. Defaults are the original feature head `ced23ddf` and the working tree. Fetch the original feature head if it is absent from your checkout. Use `--interval 10` to compare both revisions at the same faster ordinary report interval, or `--assist` to enable high-band trigger assist for both.

The replay compiles the selected revisions' PCM publisher and reader, converter, channel mixer, calibration curves, LUTs, HID scheduler and report writer. It replaces device enumeration, the Windows HID sink and the wall-clock wait. The 1 ms poll and neutral per-device routing drive the production submit path. The CSVs contain the four final amplitude bytes as held on the virtual device and a flag for each actual report. Only the optional assist supplies trigger input for these PCM-only recordings.

The fixtures include soft and hard taps, a double tap, stereo events, decays, a left-only clip, a speaker-only preamble, a sustained tone truncated with and without a host output-stream close, a steady tone with delayed callbacks and 17 independent seeded validation events. The WAV files are written alongside the traces. Each callback is available at its replay timestamp. Both revisions receive the same input and clock. No phase, gain or latency is fitted. For each side, the signed input becomes a centered 3 ms RMS reference in 8-bit units. MAE and RMSE cover the reference activity plus a 12 ms guard on each side. Edges cross two native levels and match only like-direction edges within 12 ms. Missing and extra edges are reported separately. The final drive overrun is the time the grip command remains nonzero after the last active PCM sample. This benchmark measures command fidelity. Controller acceleration, firmware buffering, radio latency and physical braking require hardware measurements.

## Ramps and independent inputs

Five additional controls use linear up/down modulation of a sinusoid: slow, fast, weak, unequal attack/release and a held-out carrier/duration. `triangle-metrics.csv` compares each slope to the analytical amplitude divided by √2 in native byte units. It includes the peak, the center time of the highest output plateau and the number of distinct values per slope. No gain or delay is fitted.

Use repeated `--wav` arguments for outside inputs, `--only` for named fixtures, `--callbacks 4 8 12` for capture packet durations and `--pcm-interval` to override only the candidate's PCM limiter. The steady-rumble interval is independent. The opt-in native route lets steep source changes use the 3 ms report spacing, while gradual changes coalesce. Setting the PCM interval to the ordinary interval limits interior updates to that rate.

The validation pack uses nine authored [Jellybit DualSense composer presets](https://github.com/Jellybit/DualSense-Haptic-Designer/tree/e4653e82cd7320263b88eaaaf3a9a8036524c6a1). Each preset is the sole clip at time zero on an untouched project and uses the project's default renderer and four-channel WAV exporter. [koshisan's haptics playback file](https://github.com/koshisan/ds5-bridge/blob/5f4ded51bb5708891331db140c1580f0cca2fe56/haptics_test.wav) and [channel test](https://github.com/koshisan/ds5-bridge/blob/5f4ded51bb5708891331db140c1580f0cca2fe56/test_pattern_stereo.wav) preserve their original stereo PCM sample values in channels 3/4. The two [Cluster Haptic Texture Dataset measurements](https://huggingface.co/datasets/tamago117/cluster-haptic-texture-dataset/tree/b7c2fb70ed2d68219389478660f35c2cd49c69fb/sensor_data/accel) use a 0° scan, 40 mm/s and 500 mN on Nyatoh wood (ID 0) and Towada stone (ID 42), repeat 0. Subtract the recording median from Z-axis acceleration, interpolate against its original nanosecond timestamps at 48 kHz and map 2 g to unit digital amplitude on both grips. No per-surface normalization is applied.

The optional `plot_validation.py DATA --out FIGURES --assist-data AUX` plots ramps and independent sources. AUX is a second replay of the Jellybit metal impact with `--assist`. To reproduce comparisons with the preceding rebase candidate, set `--original d3e45fff` in a checkout with its history.
