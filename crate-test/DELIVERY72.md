<!-- SPDX-License-Identifier: LGPL-2.1-or-later -->
# Regional recovery on 72 generated deliveries

The [generator](delivery72_cases.py) starts from two 144-picture sources. Scope tracks a small moving point over a mostly fixed panel. Platform moves foreground posts and a bar over textured scenery. Each source has 18 deliveries at two compression levels. Reusing source pictures means these 72 comparisons measure two scene families. Keep their denominator separate from the [24-case study](BETA-AV.md).

## What changed

We ran the bridge.14 CLI and FFmpeg filters on all 72 generated deliveries. Each row counts the same eligible unique pairs once after checking both input orders.

| Search | Correct / eligible | Missed | Wrong time | Ambiguous | Modified |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bridge.13, explicit relock | 6,462 / 8,264 | 1,802 | 0 | 40 | 179 |
| Bridge.14 regional picture | 6,544 / 8,264 | 1,720 | 0 | 40 | 179 |
| Bridge.14 regional audio | 6,592 / 8,264 | 1,672 | 0 | 40 | 179 |
| Bridge.14 shared clock | 6,592 / 8,264 | 1,672 | 0 | 40 | 179 |

Every baseline pair survived. The 130 additions in the audio arm were unique eligible pictures. All 48 gains over the regional picture search came from Scope at 30 to 15 fps, at CRF 27. The stricter motion and phase checks withheld 18 correct experimental additions, including all seven previous gains on this half-rate example at CRF 39. **The shared clock recovered exactly the same coordinates as audio in all 72 comparisons.** All clips start at zero. A benefit specific to audio remains unproven on these fixtures.

The baseline already accepted 40 ambiguous copies and 179 modified pictures. The harness checks that the regional pass adds no new errors. It does not claim to correct those pre-existing decisions. These results use explicit relock. File-only recovery is a separate option.

## Fixture design

The [fixture digest](delivery72_cases.sha256) covers the uncompressed YUV and PCM, selected edit paths, true matches and delivery settings. The test generates inputs in temporary folders. No source footage or network access is required.

- Encode the 256 × 144 reference with single-thread libx264 at 30 fps and CRF 19. Encode candidates at CRF 27 and 39, with a GOP of 41 and scene-cut keyframes disabled. Sound is 48 kHz mono PCM.
- The edit matrix includes unchanged content, a joint edit, two cuts, a delayed sound edit, picture-only or sound-only cuts, silence, replacement sound, sound loops, picture loops, holds, a 132-picture insertion, a 5% blend, a dissolve, ticker overlays, half-rate decimation, depth conversion and disjoint content. The depth control encodes an 8-bit source to 10-bit H.264 and normalizes back to 8-bit FFV1. It does not test HDR.
- Compare raw picture bytes before compression. A source position qualifies only if its bytes appear once on each side and it is unmodified. Count authored edits first, including any shifted altered pairs as a subset. A different source ID or unrelated insert counts as wrong time. Exclude all visits to replayed IDs from the eligible total. The labels stay outside the matching process.

## Reproduce

Run in this directory with Python 3.11+, NumPy, FFmpeg and ffprobe on PATH. FFmpeg needs libx264 with 8- and 10-bit support, PCM and FFV1. Set `FILTER` to the bridge.14 filter source tree with the Python test helpers. Set `CLI13` and `FF13` to the [Beta 2 source builds](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.2/RELEASE.md#repeat-the-tests). Set `CLI14` and `FF14` to the new CLI and patched FFmpeg. Use separate build locations.

```sh
python3 -B delivery72_cases.py
python3 -B delivery72_verify.py "$FILTER" "$CLI13" "$CLI14" \
    --baseline-ffmpeg "$FF13" --graphs "$FF14" --smoke
python3 -B delivery72_verify.py "$FILTER" "$CLI13" "$CLI14" \
    --baseline-ffmpeg "$FF13" --graphs "$FF14" --strict-baseline > delivery72.jsonl
```

The smoke run selects Scope replay at CRF 39, Scope half rate at CRF 27 and Platform depth conversion at CRF 39. In the full run, [the harness](delivery72_verify.py) prints a JSON record per comparison and one aggregate. It checks exact baseline coordinates and distances, declared additions, monotonicity, decoded frame counts, source clocks, PCM and both input orders. With `--graphs`, the [filter check](regional_verify.py) also checks emitted frame bytes, matched steps, gap coordinates, regional summaries and audio handling in both orders for all three modes. Omit that option for a CLI-only comparison.

The original .13 reference digest aggregates both directions in lexicographic source, case and CRF order. It covers pairs, matched steps, gap hints, both gap lists and both timing reports. Different local codec builds can alter the decoded material. With `--strict-baseline`, any aggregate digest mismatch fails the full run. Otherwise the report records whether the digest matched and still checks every candidate against the local .13 output. Always check the process exit status before using the results.
