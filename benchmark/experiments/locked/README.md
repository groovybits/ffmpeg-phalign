# Checking accepted frames at a deletion

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

The shared Rust matcher now checks the frames it already accepted beside a single deletion. Rust and the FFmpeg framealign filter withheld **17 of the 20** earlier false matches and **3 of 6** on new material. Neither program lost a correct pair or added a new pair in these tests. The new check is opt-in on completed files. Beta 2, native phalign and live processing are unchanged.

## What changed

The [offline experiment](../splice/) knew the crop and flagged 20 of 20 errors on the examples used to develop it. The integrated version must estimate the crop from the pictures. It also requires two diagonally opposite quadrants to confirm the same neighbor as the whole picture and detailed pixels. That extra requirement limits the influence of a ticker or station graphic in one part of the picture. It can leave a real blend unflagged when only one area is moving.

The check runs after accepted additions have been merged. It only withholds original matches. A withheld pair becomes a possible mixture and supplies no pictures to quality filters. It never fills the deletion. See the [decision rule and bounds](https://github.com/groovybits/framealign/blob/7aed69bedfb1dadb0d930bfd1f3624b8c7aa4966/CRATE.md#checking-previously-accepted-cut-endpoints).

## Measured results

Both programs agreed in both input orders. The audit checks frame positions, distances, actual timestamps, step lengths and decoded output bytes. Each case counts once. The new joint test compares complete sets of coordinates against the original matched inputs and edit map. The repeated windows are related examples.

| Source and group | Cases | Correct / eligible | Misses | Prior wrong / accepted | Current wrong / accepted |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Bus regression](audit.json) | 52 | 1,317 / 2,188 | 871 | 8 / 1,325 | 0 / 1,317 |
| [Crew regression](audit.json) | 14 | 352 / 590 | 238 | 12 / 364 | 3 / 355 |
| [Fresh Crew](graphics.json) | 9 | 352 / 381 | 29 | 6 / 358 | 3 / 355 |
| [Fresh Akiyo](graphics.json) | 9 | 183 / 381 | 198 | 0 / 183 | 0 / 183 |

On the fixed Bus display, both interfaces went from 102 to 105 correct decisions out of 122. The two unaltered runs retained 69 of 86 eligible frames. All 36 altered positions were withheld, up from 33. The 17 misses on clean pictures remain. This small display is separate from the [broader benchmark](../../RESULTS.md), which was not rerun.

For each of the three newly rejected Bus pictures, [quality.py](quality.py) checks that the original pair 20 → 20 is reported as a possible mixture. It independently selects the earlier correct frames from the original decodes. The FFmpeg graph produced identical PSNR, SSIM and VMAF NEG per-frame records on [32, 37 and 33 pairs](quality.json).

## Remaining errors

All three earlier errors still accepted on Crew involved local frame 20 at 704×480 with a 4% contribution from one of three neighbors. In a local diagnostic the two upper quadrants agreed on the contributor. The two lower ones could not confirm it. The new rule therefore preserved the original match.

The new comparisons use frames 192–239 of Crew and 96–143 of Akiyo. Each 48-frame source is tested plain, with a stationary corner graphic and with a moving lower strip. Each version has a clean control, a 4% contribution from frame 26 at 20 and an 8% contribution from frame 25 at 26. The edit removes 21–25. The graphics are part of the shared source before editing. Independent overlays and different ticker clocks remain untested by this group.

| Fresh window | Wrong before → after | Correct positions on the clean control |
| --- | ---: | ---: |
| Crew, plain | 2 → 2 | 38 / 43 |
| Crew, logo | 2 → 1 | 38 / 43 |
| Crew, crawl | 2 → 0 | 43 / 43 |
| Akiyo, plain | 0 → 0 | 11 / 43 |
| Akiyo, logo | 0 → 0 | 11 / 43 |
| Akiyo, crawl | 0 → 0 | 39 / 43 |

On the plain Crew window the two altered positions had insufficient detail for the review. The logo version retained the 4% error when the detail fit did not confirm the whole-picture direction. Akiyo is a warning about coverage. A shared moving strip supplied timing information even on the earlier build. Without it both builds missed 32 of 43 clean positions. A useful next control keeps the same strip on different background pictures.

## Reproduce

Use Python 3.11+, NumPy, curl and an assembly FFmpeg with ffprobe, MPEG-2 and libx264. The recorded encodes used FFmpeg 9.0.1. Build matched pairs using the [benchmark configuration](../../Dockerfile). Put each pair of executables in a separate directory as framealign and ffmpeg.

| Directory | Rust core | FFmpeg adapter |
| --- | --- | --- |
| PRIOR | [1129b93](https://github.com/groovybits/framealign/tree/1129b93bf69688ea970d2f8f394c049558c925e1) | [3eeac91](https://github.com/groovybits/ffmpeg-phalign/tree/3eeac912ebaf5682336e397498dbd1b99cf75cf1) |
| NEXT | [7aed69b](https://github.com/groovybits/framealign/tree/7aed69bedfb1dadb0d930bfd1f3624b8c7aa4966) | [8bf4c24](https://github.com/groovybits/ffmpeg-phalign/tree/8bf4c24b1a9fcfcfa8f4a09f5efbe54fd90455b8) |

Run from this directory. The ledger verifier needs no media or custom binaries.

```sh
python3 verify.py
```

For new results, set CACHE to a folder holding the [pinned](../../sources.json) Bus, Crew and Akiyo CIF inputs. Review [source terms](../../README.md#sources-and-attribution). Use a writable local temporary directory with the default 16 GiB reserve plus 256 MiB of scratch space. The first check reuses the [previous paired maps](../splice/) and requires their exact stream digests. The graphics check runs both versions. Each case directory is discarded after use.

```sh
set -eu
mkdir results
set -- --build "$NEXT/framealign" "$NEXT/ffmpeg" --cache "$CACHE" --offline
python3 check.py "$@" --out results/audit.json
python3 graphics.py "$@" --prior "$PRIOR/framealign" "$PRIOR/ffmpeg" --out results/graphics.json
python3 quality.py "$@" --out results/quality.json
python3 verify.py results
```
