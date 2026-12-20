# Matching fine detail and detecting blends

This branch adds two optional checks to the Rust-backed FFmpeg filter. The default matcher stays unchanged. The [build instructions](BRIDGE.md) pin the Rust implementation used here. The original native PHAlign filter remains available.

See [the follow-up context measurements](CONTEXT.md) for the next experiment, including its losses.

## What failed

A visual hash can lose the information that distinguishes fast, fine detail. In the initial 54 tests, 530 of the 686 misses involved a moving tile pattern. A corner graphic accounted for another 153. The 99 false accepts were a different problem. Each was a mixture that still looked close to the underlying picture.

The first check compares spatial detail across consecutive frames and requires the same choice in both directions. It can exclude a small fixed graphic while comparing the rest of the picture. The second check examines the motion left after accounting for translation, contrast and brightness. It asks whether several regions and nearby pictures support the same fractional timing shift. A known change in offset stops the check from borrowing evidence across that edit.

## Paired measurements

The CLI and FFmpeg filter used the same inputs. Checks compare indices, hash distances and observed timing steps. Reverse input order must yield the same accepted pairs. Each comparison contributes its forward result once. Only unique eligible pairs count toward recovery. A blended picture at the correct time is a wrong accept.

| Generated tests | Eligible | Baseline correct → new | Miss rate before → after | Wrong accepts before → after | Wrong among accepted before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Reference, 54 comparisons](parity-detail.json) | 3,359 | 2,673 → 3,248 | 20.42% → 3.30% | 99 → 3 | 3.57% → 0.09% |
| [Development, 40 comparisons](detail-development.json) | 2,320 | 1,562 → 1,854 | 32.67% → 20.09% | 61 → 16 | 3.76% → 0.86% |
| [Fresh challenge, 48 comparisons](detail-challenge.json) | 2,792 | 1,438 → 1,494 | 48.50% → 46.49% | 79 → 34 | 5.21% → 2.23% |

The reference baseline is in [parity.json](parity.json). The reference tests informed development. The added 40 cases use a synthetic moving weave and multiple moving objects. Texture alone recovered 1,864 genuine pairs in that set with 61 wrong. Adding the blend guard removed 45 wrong pairs and cost 10 correct pairs. The two new options also retained all 870 eligible pairs in the separate 11 gap and cadence cases with distant recovery enabled.

The final 48 comparisons use a fractal zoom and a rotating spiral generated after freezing this version. They include combinations of an overlay and a blend. All 34 remaining wrong pairs were blends in the zoom. One case with a 15% contribution from the next picture at H.264 CRF 39 accounted for 22 of them. At CRF 39 overall, genuine recovery fell from 415 to 408. At CRF 27 it rose from 1,023 to 1,086. A logo was present in 706 of the 1,298 misses. The spiral alone accounted for 873 misses. These groups overlap.

**Decision.** Keep both checks optional. These scenes are now regression cases. They cannot establish an accuracy rate for arbitrary programming. The next independent test should include naturally filmed motion, weak blends and independently encoded clean controls.

## What the clean control shows

In a [paired zoom test](PAIRED-ZOOM.md), the matcher found all 23 clean pictures at either compression level. With 15% of the next picture added, it accepted 2 of 23 blends at CRF 27 and 22 of 23 at CRF 39. Every accepted pair had the right index. The remaining problem in that interval is deciding which pictures are safe to score.

## Reproduce

Use the [research build](BRIDGE.md) and the generated-cases checkout specified there. Set `FF` to the patched FFmpeg and `CLI` to the matching Rust command. The separate FFmpeg on PATH generates inputs and needs libx264, FFV1, testsrc2 and mandelbrot. The measurements used FFmpeg 9.0.1, Python and NumPy. Run in a directory with fresh output names.

```sh
python3 test_parity.py "$FF" "$CLI" ../generated-cases --enhanced --json reference-run.json
python3 test_bridge.py "$FF" "$CLI" --enhanced
python3 test_detail.py "$CLI" development-run.json --filter "$FF"
python3 test_detail.py "$CLI" challenge-run.json --challenge --modes baseline combined --filter "$FF"
```

Use the filters directly on a short pair. The shared Rust profile includes mean64, temporal matching, SADD, mixture review and overlay recovery.

```sh
"$CLI" --phash mean64 --temporal --sadd --check-mixes --recover-overlays --relock --texture --blend-guard reference.mkv candidate.mkv -o checked.json
"$FF" -i reference.mkv -i candidate.mkv \
  -filter_complex '[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1[r][c];[c][r]ssim=stats_file=checked-ssim.txt' \
  -f null -
```

The CLI field `texture_recovered_left` lists accepted reference indices recovered using spatial detail. Their actual hash distances can exceed the usual cutoff. The blend guard adds `motion_consensus` to the reasons in `possible_mixtures`. The adapter still waits for both streams to end and remains limited by the combined pixel budget. Use the graph for bounded experiments.
