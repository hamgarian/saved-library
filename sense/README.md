# Sense (Optional)

Optional video/audio measurement, blind judge packing, and editing-range profiling tools. No personal clips or creator lists are bundled.

## Install

```bash
pip install -e ".[sense]"
```

Requires `ffmpeg` / `ffprobe` on `PATH`.

## Commands

```bash
# Measure motion timing, easing curves, audio sync, and basic QA on a clip
python -m sense.measure clip.mp4 --out report.json
python -m sense.measure --selftest

# Build a shuffled calibration rating set from your own clip manifest
python -m sense.rating_set --manifest my-clips.json

# Pack blind judge comparisons and compare agreement against /rate verdicts
python -m sense.calibrate pack --topics my-topics.json
python -m sense.calibrate report

# Build / check editing-profile ranges (writes <data_dir>/TASTEBOOK.md)
python -m sense.tastebook build
python -m sense.tastebook check clip.mp4
```

See [`TASTEBOOK.template.md`](TASTEBOOK.template.md) for the tracked measures.
