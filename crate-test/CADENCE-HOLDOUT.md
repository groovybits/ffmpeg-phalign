# Cadence and temporal mixture holdout

This synthetic test fixes the sequence, edits, PCM, expected presentation timestamps and eligibility before either matcher runs. The SHA-256 covers the decoded source data before compression, the edit metadata and the encoding recipe. FFmpeg and libx264 releases may affect compressed pictures. The verifier checks every encoded presentation timestamp and every PCM sample before scoring. Temporary sources and graph outputs are removed after each comparison.

Install Python 3.11 or newer, NumPy and FFmpeg with libx264 and ffprobe on PATH. Run from crate-test with assertions enabled. Set BRIDGE to the filter tests directory containing test_replays.py and test_audioalign.py. Set BASE and NEXT to directories with paired framealign and ffmpeg binaries. Both builds must expose the regional switches and diagnostics used by regional_verify.py.

```sh
python3 -B cadence_cases.py
python3 -B cadence_verify.py "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" > baseline.json
python3 -B cadence_verify.py "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" \
    --candidate-cli "$NEXT/framealign" --candidate-ff "$NEXT/ffmpeg" > comparison.json
```

Sixteen comparisons cover two synthetic scenes at eight deliveries each. The test varies 2:1 and 3:2 decimation, motion, cuts, repeated frames, blends in part of the picture, audio content, presentation offsets and compression. Results are stress measurements. They do not estimate frequency of these edits in real broadcasts.

- A correct match must have one exact source identity on each side before re-encoding. Modified pictures are excluded even if compression later erases their visible differences. A repeated identity paired at either occurrence is ambiguous. A source mismatch on an unmodified frame counts as wrong time.
- Original is the baseline explicit relock map with replay and chroma guards. Each mode must retain that map including distances. Added scores only positions outside this map. Total includes original errors. Candidate gains and losses compare the two opt-in builds under the same mode.
- Reverse-order coordinates and distances must agree. Per-build FFmpeg checks cover timestamps, pair indices, distances, steps, gap hints, regional counters, raw YUV output and aligned PCM or an explicit absence of audio lock. Results are counted once per clip comparison across both orders.
- An assertion failure stops verification. This additive comparison also checks that every prior pair and its distance survived. A complete JSON report with exit code 1 means the recovery gate failed. Both tested revisions produce this result. Existing original errors are reported separately. A candidate is judged on all of its additions over original even when a mistake also appeared in baseline recovery.
