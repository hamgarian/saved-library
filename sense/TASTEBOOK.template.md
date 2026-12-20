# TASTEBOOK (Template)

Run `python -m sense.tastebook build` against your own local library to measure showcase/edited reference clips and generate `<data_dir>/TASTEBOOK.md`.

No personal measurements or creator lists are bundled in this public repository.

## Measures tracked

| Measure | Meaning |
|---|---|
| length (s) | Total clip duration |
| average motion (% pixels/step) | Frame-to-frame pixel change |
| stillness (% of time) | Share of near-static steps |
| event rate (per s) | Separate bursts of visual change per second |
| event length (s) | Mean burst duration |
| sharpness (Laplacian variance) | Edge crispness |
| colour saturation (0–1) | Mean HSV saturation |
| contrast (grey std) | Light-dark spread |
| hard cuts (per s) | Instant scene changes per second |

Values outside the 10th–90th percentile range are prompts for review ("was this intentional?"), not automatic pass/fail taste judgments.
