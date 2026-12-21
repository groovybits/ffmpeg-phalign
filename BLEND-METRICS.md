# Which picture should a blended frame be compared with?

Christi Kennedy · Ensomnia Labs · December 20, 2026

One H.264 delivery scored 37.40 dB PSNR against the blend that went into the encoder and 16.63 dB against motion rendered for the same instant. The reference determines which question the score answers.

## A controlled frame rate conversion

The [test](metric_demo.py) renders a moving scene at 48 fps and supplies its even frames to FFmpeg at 24 fps. It keeps the original odd frames separate for evaluation. FFmpeg’s [minterpolate filter](https://ffmpeg.org/ffmpeg-filters.html#minterpolate) with `fps=48:mi_mode=blend:scd=none` inserts a midpoint between adjacent input pictures. The test checks each sample against the rounded average, then encodes the first 96 pictures with x264 veryfast at CRF 24. There are 48 original and 48 inserted positions.

| Reference at inserted times | Question | PSNR (dB) | SSIM | VMAF |
| --- | --- | ---: | ---: | ---: |
| Earlier picture held | How different is the delivery from frame repetition? | 19.00 | 0.6134 | 2.98 |
| Actual pre-encode blend | How well did encoding preserve the intended conversion? | 37.40 | 0.9646 | 99.95 |
| Withheld 48 fps picture | How closely does playback reproduce the original motion? | 16.63 | 0.3407 | 20.75 |

The [scores and frame maps](blend-metrics.json) use the same decoded delivery each time. All three filters ran on continuous 96-picture timelines, with the candidate first. The table summarizes the 48 inserted positions from those runs. PSNR uses the pooled mean squared error across YUV420P samples, verified independently per picture. SSIM and VMAF are arithmetic means. VMAF can depend on neighboring pictures. This small generated scene at 256 × 144 is a reference-selection example. Its scores cannot predict viewer preferences. A high score for encoding fidelity can coexist with visible double edges.

For alignment, the 24 fps input and 48 fps delivery were the only inputs. The enhanced bridge.10 CLI and Rust-backed filter both returned exactly the 48 pairs at indices (i, 2i) in either order. Neither accepted an inserted picture. The CLI reported zero possible mixtures. Leaving a gap does not establish why that picture exists. Native PHAlign with window 32 and SADD emitted no pairs here.

For unknown material, retain the original time, the proposed contributing indices and any uncertainty separately. A fitted mixture can describe residual error. Using a candidate to fit its own reference biases a quality comparison. If the conversion recipe is unknown, keep such a fit out of the direct-pair quality score and report the coverage of that score.

## Can color recover pictures with a repeated brightness grid?

The [Rust probe](https://github.com/groovybits/framealign/blob/b5b31b7db8786d3609ee67b77a1dd3e0415867d7/repeated_detail.rs) works outside both shipping programs. It tests whether a repeated 16 × 16 brightness grid hides distinct detail. It only proposes pairs. The [test runner](test_repeated_detail.py) checks both input orders and compares CLI and filter indices, distances, steps, timestamps and original decoded YUV bytes. Baseline matches remain unchanged. Neither the shared matcher nor native PHAlign emitted a pair on these deliberately difficult fixed-brightness scenes.

| Cumulative screen on 54 comparisons | Correct proposals | Blends | Wrong instant | Ambiguous copy |
| --- | ---: | ---: | ---: | ---: |
| 1. Reciprocal 32 × 32 YUV choices | 1,699 | 713 | 187 | 1 |
| 2. Local motion before and after | 864 | 106 | 0 | 0 |
| 3. Adjacent reciprocal choices at the same offset | 851 | 106 | 0 | 0 |
| 4. Finer 8 × 8 motion test | 636 | 29 | 0 | 0 |
| 5. Three consecutive fine checks | 518 | 12 | 0 | 0 |

Among 1,917 eligible pairs, all 518 surviving correct proposals and all 12 errors came from lossless comparisons. Stage 4 found 82 correct and four modified positions at CRF 24, and one correct at CRF 38. The final rule discarded every proposal at both lossy levels.

The initial disk and second diamond tests retained 190 correct proposals each without a final error. A subsequent control moved the target just one fifth of the way toward the next picture at the intervening instant. A 5% blend toward that intermediate picture approximates a 1% shift toward the next full step. The slow controls retained 138 correct and 12 modified pictures, including the isolated pulse. A sequence can support a consistent but incorrect interpretation even without compression. **Keep all proposals outside the metric path.**

The first screen rejects exact full-thumbnail repeats and flat frames. It compares squared errors within 96 positions each way, requiring a 5% advantage over the runner-up and RMS at most six levels. Only ambiguous positions consistent with existing matches qualify. The motion tests use the most active 8 × 8 square in any plane on each side in time. They screen the direction of both motions and the residual projected onto their average. The fine test uses 128 × 72 chroma and pooled brightness with a tighter projected shift limit of 1/80 of a step. Both stages use decoded inputs only. The probe loads short clips into memory and has no live-mode claim.

## Reproduce

[Generated schedules and proposals](repeated-detail.json) · [Recount](verify_repeated_detail.py) · [Previous gap and blend controls](GAP-ORDERS.md)

Use Python 3.10 or newer with NumPy. Run the recount in this directory. To regenerate, follow [the bridge build](BRIDGE.md#reproduce-the-build) for the matched bridge.10 programs. Set CLI and FF to their paths. FF needs libvmaf, psnr and ssim. Keep an FFmpeg with libx264, FFV1 and minterpolate, plus ffprobe, on PATH. Set CORE to the FrameAlign source at commit b5b31b7db8786d3609ee67b77a1dd3e0415867d7. Encoding, conversion and metric versions can affect the results.

```sh
python3 verify_repeated_detail.py
rustc --edition=2021 -D warnings -O "$CORE/repeated_detail.rs" -o detail
python3 test_repeated_detail.py "$CLI" "$FF" ./detail new-detail.json
python3 metric_demo.py "$CLI" "$FF" new-metrics.json
```
