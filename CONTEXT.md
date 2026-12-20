# What can the pictures before and after tell us?

A blend and a compressed copy can point to exactly the same moment. To tell them apart, compare the difference between inputs with the direction in which the picture is changing. Then check whether a similar offset already exists on both sides of that stretch.

The optional `context=1` filter setting runs the shared [Rust implementation](https://github.com/groovybits/framealign/blob/e794deb38888f806d0c6c35a91402205421cfd00/context.rs). The equivalent CLI switch is `--context`. Neither is on by default. The filter still buffers both clips to EOF. All the observations below are from generated scenes. Repeated encodes of a scene are correlated.

## How much of a neighboring frame is visible?

The [controlled zoom](estimate_shift.py) puts a measured amount of the previous or next frame into pictures 29–51. We encode the clip and the unmodified control separately. For each of the 21 interior pictures, take the mean of both inputs' centered temporal differences as a motion vector. Project the difference between the inputs onto this vector after removing the mean brightness change. The result is a signed timing estimate in frames.

| Next picture added | H.264 CRF 27 median | CRF 27 middle 80% | H.264 CRF 39 median | CRF 39 middle 80% |
| --- | ---: | ---: | ---: | ---: |
| 0% | 0.005 | −0.011 to 0.037 | −0.029 | −0.107 to 0.074 |
| 10% | 0.098 | 0.081 to 0.130 | 0.120 | 0.038 to 0.153 |
| 15% | 0.147 | 0.126 to 0.181 | 0.128 | 0.017 to 0.230 |
| 20% | 0.207 | 0.183 to 0.252 | 0.170 | 0.034 to 0.248 |

The [recorded estimates](shift.json) include reverse motion, 5% and 30%. At lighter compression a 15% blend produces close to a 0.15-frame shift on this scene. At stronger compression the distributions overlap. The middle 80% spans the 10th to 90th percentile across positions. A residual can also include spatial shifts, changing light or a moving graphic. The remainder of the projection cannot be labeled entirely as compression.

## What the matcher actually did

Both versions used mean64, temporal matching, color differences, mixture review, overlay recovery, distant recovery, texture and the blend guard. Only the second version enabled context. The CLI and patched FFmpeg agreed on accepted indices, distances and timing steps in both directions. Count forward results once. A blend at the correct index is a wrong match. Repeated source IDs are excluded from direct eligibility.

| Experiment | Eligible | Correct before → after | Wrong before → after |
| --- | ---: | ---: | ---: |
| [54 reference comparisons](parity-context.json) | 3,359 | 3,248 → 3,248 | 3 → 1 |
| [40 weave and shape comparisons](before-after.json) | 2,320 | 1,854 → 1,853 | 16 → 13 |
| [48 zoom and spiral comparisons](before-after.json) | 2,792 | 1,494 → 1,494 | 34 → 26 |
| [48 ticks and waves comparisons](before-after.json) | 3,030 | 587 → 587 | 17 → 12 |
| [24 marker comparisons](bracket.json) | 1,515 | 975 → 985 | 62 → 62 |

The previous reference run is in [parity-detail.json](parity-detail.json). The [paired zoom](paired-context.json) retained all 23 clean positions. At CRF 39, accepted 15% blends fell from 22 to 16. At CRF 27 two blends were still accepted. Another scene lost one genuine match near a five-picture blend. A moving pattern on a static background yielded zero accepted pairs across 1,515 eligible positions in the ticks half of the ticks and waves set. The [moving-region pilot](LOCAL-PATCH.md) investigates how to obtain a first trustworthy match in that situation. It runs separately from the filter.

The new recovery pass needs two previously screened matches at the same offset. It considers up to 23 intervening pictures. It predicts persistent spatial differences using the preceding and following pictures, checks both transitions and compares the candidate against every competitor in that interval. It never fills a gap on timing alone. The guard compares an eight-frame neighborhood on each side with observations 13–26 positions away. It stops at known offset changes and abstains when either flank lacks enough samples. At the first and last 17 positions this extra check cannot run. Other checks remain active.

Two failures changed the implementation. A brightness ramp with disjoint interiors produced eight wrong matches. The corrected test discounts uniform exposure changes and requires spatially varying motion. A later marker trial recovered 30 genuine pairs but admitted two additional blends. A numerical floor intended to stabilize low-motion votes was hiding large fractional offsets. Using the actual motion energy for individual recovery kept ten new true matches with no additional wrong matches. The 62 existing false accepts remain a serious limitation. Keep the option experimental.

## Isolating the effect of the surrounding noise

A [separate diagnostic](study_local_bias.py) assumes equal timing at 128 × 72. It does not know which frames were mixed. It compares the raw 17-frame vote with one corrected for the larger same-direction median on either flank. With only 80 frames, the common evaluation range is positions 17–62 inclusive. Each of 24 conditions has a clean encode and an encode with a 23-picture blend. This is a larger measurement grid and a different decision rule from the 16 × 16 Rust stage.

| On the same supported positions | Blends flagged / 552 | Clean controls flagged / 1,104 | Other clean positions on edited input flagged / 552 |
| --- | ---: | ---: | ---: |
| Local vote | 300 | 38 | 2 |
| After subtracting surrounding bias | 254 | 0 | 0 |

The calibrated test trades 46 detections for 40 fewer false alarms on these scenes. It still misses 298 blends. This is a controlled signal study. Do not treat it as end-to-end matcher accuracy. See [measurements](bias-context.json) for individual positions, including raw observations outside common support.

## Reproduce

Follow [the paired build instructions](BRIDGE.md) including the pinned generated inputs for the reference tests. Set `CLI` and `FF` to the resulting binaries. Use Python with NumPy and a separate FFmpeg with FFV1, libx264, mandelbrot and testsrc2 on PATH. Use new output filenames.

```sh
python3 -B test_context.py "$CLI" "$FF" context-run.json --regression
python3 -B test_bracket.py "$CLI" "$FF" marker-run.json
python3 -B ramp_test.py "$CLI" "$FF"
python3 -B test_paired_zoom.py "$CLI" paired-run.json --context --filter "$FF"
python3 -B test_bridge.py "$FF" "$CLI" --enhanced --context
python3 -B test_parity.py "$FF" "$CLI" ../generated-cases --enhanced --context --json reference-run.json
python3 -B estimate_shift.py estimates-run.json
python3 -B study_local_bias.py bias-run.json
```

In an existing graph the option is `[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1[r][c]`. In CLI JSON, inspect `context_recovered_left` and `context_shift` in `possible_mixtures`. Quality filters receive the original frames of accepted pairs.

The [motion-window follow-up](MOTION-WINDOWS.md) tests first matches in quiet scenes, dropped pictures and mixtures down to 5%. It records why the recovery rules remain experimental.
