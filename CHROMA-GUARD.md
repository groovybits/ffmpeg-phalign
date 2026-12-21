# Screening color timing conflicts before scoring

Christi Kennedy · Ensomnia Labs · December 20, 2026

A ticker can advance while the brightness image stays the same. Two feeds can then look identical to a luma matcher even when they share no source ticks. Bridge.10 adds an optional check for this case in the [Rust engine](https://github.com/groovybits/framealign/blob/b69a9d5f463921c512003643d6dd0f3ef166b40c/chroma.rs). The standalone command and FFmpeg's `framealign` filter now withhold suspect pairs before they reach quality metrics.

**On the previous 168 comparisons, the check removed 471 of 3,024 wrong matches (15.58%) and kept all 2,239 correct matches.** Another 30 compressed comparisons added a moving pennant and spatial registration controls. On these, it removed 360 of 384 wrong matches and kept all 1,468 correct matches.

## What changed

Use `--guard-chroma` with the CLI or `guard_chroma=1` on `framealign`. Both default to off. The [earlier diagnostic](CHROMA-MOTION.md) warned about two moving color planes. It missed every wrong pair when just one plane moved. This version accepts evidence from one plane only when the other is quiet in those regions. It also requires persistence and checks for small spatial offsets. The diagnostic's proposals for missing frames remain outside the scoring path because 5% mixtures fooled the recovery rule.

| Opposite ticks with no shared IDs | Wrong before | Withheld | Wrong after |
| --- | ---: | ---: | ---: |
| Two moving planes, strip and orbit | 256 | 240 | 16 |
| Only Cb or Cr moving, orbit | 253 | 231 | 22 |
| New pennant, one or both moving | 384 | 360 | 24 |
| **Total** | **893** | **831** | **62** |

These are the only 14 comparisons in which the map changed. Endpoints lack sufficient neighbors. A short interruption in the matching run can also defeat the check. A gap marked `chroma_conflict` records both withheld positions in the CLI report. A remaining pair is still a hypothesis.

## Why check spatial registration?

In the slow pennant sequence, moving the color plane horizontally by one sample produces exactly the same pixels as advancing to the next source tick. The test verifies this equality before compression. With no extra evidence, these two editing histories cannot be distinguished. A first pass without a spatial check rejected 360 correct positions across the six one-sample horizontal controls. I used that failure to design the contrast check, so these are development controls.

The final check retained every previously correct position in the new same-time comparisons. The rows below each have 384 eligible pairs. Missing positions were already absent with the check disabled.

| Same-time control | Correct before and after | Missing |
| --- | ---: | ---: |
| Clean re-encode | 379 | 5 |
| Half sample horizontally | 382 | 2 |
| One sample horizontally | 384 | 0 |
| One sample vertically | 323 | 61 |

## All 198 generated comparisons

| Matcher | Correct | Missed of 6,844 eligible | Wrong / emitted | Ambiguous copies |
| --- | ---: | ---: | ---: | ---: |
| Shared Rust, guard off | 3,707 | 3,137 | 3,408 / 7,193 (47.38%) | 78 |
| Shared Rust, guard on | 3,707 | 3,137 | 2,577 / 6,362 (40.51%) | 78 |
| Native PHAlign, window 32 and SADD | 3,269 | 3,575 | 3,380 / 6,672 | 23 |

The test deliberately concentrates on known failures, including mixtures and clips with zero eligible pairs. It measures neither typical broadcast accuracy nor an increase in recovery. The guard adds no matches. Independent overlays, larger registration errors or other transforms can still produce false alarms. For a measurement of the underlying program, inspect what was withheld. Removing difficult frames can bias quality averages.

## Decision rule

1. In each 32 × 32 color plane select up to four 8 × 8 areas per input by the strongest spatially centered change to either neighbor. Require at least four levels RMS. Intersect the selected locations across streams. Keep only locations with luma change at most three levels RMS on both steps of both inputs.
2. Project the difference between matched colors onto the next step on one side and the preceding step on the other. Test the reverse direction too. Both steps need at least eight levels RMS and both projections must fall between one quarter and three quarters of a step. Require a unique direction. Suppress a vote when the mean absolute difference is at most half of the stronger horizontal or vertical neighbor contrast averaged across both pictures.
3. Require both planes to agree, or one active plane with the other quiet at the same locations in both inputs. Withhold only the middle of three adjacent matched pairs with the same supporting planes and direction. Evaluate all votes before changing the map. A gap breaks the run. Five decoded pictures are needed, including two on each side.

This is a bounded batch filter. The reader retains two previous thumbnails and selected tile samples per frame. The FFmpeg adapter still waits for both inputs to end.

## Reproduce

[Generated schedules and emitted maps](chroma-guard.json) · [Independent recount](verify_chroma_guard.py) · [Generator and byte checks](test_chroma_guard.py) · [Build both programs](BRIDGE.md#reproduce-the-build)

The recount uses source identities and Python 3.10 or later. It checks the original 168 maps against the saved study, checks eligible and repeated positions, and requires a strict subset of the original wrong matches overall. To regenerate the evidence, first build the pinned CLI and filter and set `CLI` and `FF` as in the build instructions. Have NumPy, ffprobe and a separate FFmpeg with libx264 on PATH.

```sh
python3 verify_chroma_guard.py
python3 test_chroma_guard.py "$CLI" "$FF" new-guard.json
python3 verify_chroma_guard.py new-guard.json
cmp chroma-guard.json new-guard.json
```

Add `--fresh-only` to the generator for the 30 new cases. Each comparison counts once. Both directions run with and without the guard. The harness checks pair indices and distances, steps, original timestamps, gap reasons, recovery lists and complete decoded output pixels. The native filter runs separately in both directions. Generated clips use 256 × 144 YUV420P at 30000/1001 fps, single-thread x264 veryfast, CRF 22 versus 28 or 39. Encoder versions can change exact results.

For a direct comparison, run these commands again with the last guard option removed in each.

```sh
"$CLI" --phash mean64 --temporal --sadd --check-mixes --recover-overlays \
  --relock --texture --blend-guard --context --guard-replays --guard-chroma reference.mkv candidate.mkv
"$FF" -i reference.mkv -i candidate.mkv -filter_complex \
  '[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1:guard_replays=1:guard_chroma=1[r][c];[c][r]psnr=stats_file=psnr.txt[p]' \
  -map '[p]' -f null -
```
