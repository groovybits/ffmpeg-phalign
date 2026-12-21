# Detecting a blend after the matcher has accepted the frame

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 diagnostic

**All three known Bus errors were already present before regional recovery.** Tightening the rules for adding pairs would leave those errors in place. An offline check of the existing matches flagged all three, including the 2% change at 704×576. The same check initially failed to evaluate a second source, Crew.

This experiment uses the opt-in [Rust core](https://github.com/groovybits/framealign/tree/1129b93bf69688ea970d2f8f394c049558c925e1) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/3eeac912ebaf5682336e397498dbd1b99cf75cf1). The diagnostic reads their maps. It cannot create pairs or change either executable. Beta 2, live mode and native phalign are unchanged.

## What both programs actually returned

The 48-frame MPEG-2 stream resizes the full 720-pixel raster to 704. The 43-frame AVC stream crops eight pixels per side and omits source pictures 21–25. Frame numbers start at zero. Each altered file mixes two source pictures at one position before encoding. A mixture has no exact single-source match.

| Input group | Cases | Correct / eligible | Missed | Wrong / accepted |
| --- | ---: | ---: | ---: | ---: |
| Bus clean, 480 and 576 lines | 2 | 69 / 86 | 17 | 0 / 69 |
| Bus at the same cut, 1%, 2% and 4% | 36 | 946 / 1,512 | 566 | 3 / 949 |
| Bus starting at 48, bilinear | 7 | 121 / 295 | 174 | 0 / 121 |
| Bus starting at 96, Lanczos | 7 | 181 / 295 | 114 | 5 / 186 |
| Crew starting at 144 and 240 | 14 | 352 / 590 | 238 | 12 / 364 |

The [Bus audit](audit.json) and [Crew audit](challenge.json) count a case once. Both input orders passed the [CLI and filter comparisons](../../transport.py) of indices, distances, steps, timestamps and decoded output bytes. Every false match was in the initial map. The regional additions contained none of them. The first 38 encodes also agree with the [earlier results](../edges/) on input hashes, eligible and correct counts, and wrong coordinates.

For the fixed 122-check display, count the 86 clean positions and just the altered position in each of the 36 adjacent tests. Both programs pass 102 checks, including 69 exact matches and 33 correctly withheld mixtures. They accept three blends and miss 17 clean pictures. The filter now has results on all 36 alterations. This extends coverage with no change to the build.

## Why the second source mattered

At a cut, three pictures could leave a trace on frame 20. Frame 19 is on the intact side, 21 disappears in the edit and 26 follows the cut. The [first review](review.json) checked for a contribution from across the edit. It flagged six of eight accepted Bus mixtures. Both remaining errors pointed at the deleted neighbor. Applying the same rule to that direction flagged both.

We then froze those two checks and tried two later windows of Crew. **The review reached none of the 28 accepted endpoints.** Each quadrant needed at least 8,192 detailed pixels. The largest quadrant had 7,743. The whole pictures had 9,941–16,014 detailed pixels each.

The following tests were exploratory, after observing that failure. Requiring 8,192 detailed pixels and 8,192 smoother pixels over the picture as a whole let both directions run on Crew. They flagged eight errors. Testing the intact side with the same rule flagged four more.

| Offline review | Correct endpoints tested | False matches tested | Across cut | Deleted neighbor | Intact side | Correct pairs that would be lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Bus, pooled detail](bus-support.json) | 13 | 8 | 6 | 2 | 0 | 0 |
| [Crew, pooled detail](crew-support.json) | 16 | 12 | 4 | 4 | 4 | 0 |

Only 49 accepted endpoints reached the pooled fit. The other 1,640 accepted coordinates did not enter it. The 20 flags agree with the injected neighbor in each case. Related encodes reuse the same pictures. A single detailed graphic could dominate the pooled measurement. These results cannot establish general safety or improve the [broader benchmark](../../RESULTS.md) score. The next test needs unseen cuts, localized overlays and automatic geometry before a shared Rust change.

## How to read the test

* The review puts the longer deck first. It looks for one jump between two supported offsets consistent with the length difference. The closest accepted pairs across it may be up to six shorter-deck positions apart. The inferred opposite frame must have less than a quarter of the adjacent missing picture's mean squared error against the next shorter-deck picture.
* The centered crop is known for this experiment. A two-radius spatial fit accounts for resampling and edge sharpness. The remaining luma difference is fitted against the three temporal contributions together. The procedure uses the pictures and accepted pairs. The edit map is used separately to grade the result.
* For a flag, the same positive contribution must exceed 0.5% and twice the magnitude of either alternative in both the full interior and detailed pixels. These fitted values can differ from the injected blend percentage after compression. In each report, ppm lists parts per million for the intact, across-cut and deleted neighbors, first over the interior and then over detailed pixels.
* The first-pass review field flag refers only to the across-cut test. The pooled reports record the final three-way decision in vote. Empty candidate lists mean no fit was made. A review never supplies credit for a missed pair.

## Reproduce

Run from this directory with Python 3.11+, NumPy, curl, ffprobe and an assembly FFmpeg with MPEG-2 and libx264. The saved streams used FFmpeg 9.0.1. Point NEXT at the pinned matched binaries and CACHE at the verified [Bus and Crew CIF inputs](../../sources.json). See [source terms](../../README.md#sources-and-attribution) and [build settings](../../Dockerfile). Omit --offline to fetch missing inputs. Temporary encodes use system scratch with a default 16 GiB reserve plus 256 MiB. Different assembly builds may produce different bytes. The runner checks earlier stream digests before making a comparison.

Check the included maps without downloading footage first.

```sh
python3 verify.py
```

For fresh results, use a new directory.

```sh
set -eu
mkdir results
set -- --offline --cache "$CACHE"
python3 audit.py "$@" --build "$NEXT/framealign" "$NEXT/ffmpeg" --out results/audit.json
python3 review.py "$@" --audit results/audit.json --out results/review.json
python3 challenge.py "$@" --build "$NEXT/framealign" "$NEXT/ffmpeg" --out results/challenge.json
python3 support.py "$@" --audit results/audit.json --out results/bus-support.json
python3 support.py "$@" --challenge results/challenge.json --out results/crew-support.json
python3 verify.py results
```
