# Did the edit survive compression?

Christi Kennedy · Ensomnia Labs · Beta 7 diagnostic · December 22, 2026

The same two frames can agree on **when** something happened and disagree on **what** survived. A source edit can also disappear in the encode. We traced 28 returns at deliberately edited positions in the [existing AVC experiment](FLANK.md#what-survived-compression). Every returned timestamp was right. All 28 still count as errors under the exact-source rule.

## Where the 28 came from

The [observer](identity-check.py) traced decisions using the pinned Rust core. Its ordered maps, distances and output pixel digests matched the [prior CLI and FFmpeg checks](sync-native.json) in both directions. These are 30 trials with 27 distinct decoded inputs across five development sources. We counted each trial once. There are no new native scores.

| Admission stage | Entire delivery identical | Same frame only | Luma patch unchanged, other samples different | Luma patch changed | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial walk | 2 | 0 | 1 | 6 | 9 |
| Temporal recovery | 0 | 0 | 0 | 3 | 3 |
| Same-clock recovery | 2 | 1 | 4 | 9 | 16 |
| Total | 4 | 1 | 5 | 18 | 28 |

We compared all decoded YUV samples against the corresponding **unmodified encode**, then the target frame, then the 16×12 luma rectangle. The categories are exclusive. The encoder settings and presentation times were held fixed. The source edits in Akiyo at CRF 32 were the only two withheld positions. Stage labels describe the last uninterrupted admission into the final map. A rule confined to same-clock recovery would miss half of the 18 returns with a measurable change in the patch.

## What a local warning can tell us

The [Rust probe](identity.rs) sees only accepted picture pairs, in order. For each 12×8 luma patch on a four-pixel grid it compares the signed average difference between decks against the same location in two earlier and two later accepted pairs. It keeps five sets of patch summaries. The caller leaves a center unscored if the support fails the [offset and time checks](history-gate.py) within 12 positions. Neither the detector nor the matcher receives the target locations or an unmodified comparison encode.

We kept the previous three-level bias, two-level increase and 75% agreement requirements. Here the increase must beat **every** same-sign neighbor, with opposite-sign history counted as zero. A sample agrees when it differs by at least two luma levels in the direction of the patch mean. The scan covers all admission stages, only luma, and has no picture-wide exemption. The highest scoring patch wins with ties resolved in raster order. To credit localization, that patch must fit entirely inside the edited rectangle, with the expected sign relative to the measured net change. An alert elsewhere gets no credit.

| x264 setting | Supported pairs per arm | Alerts on unmodified arm | Changed patches among edited returns | Located | Alert at edited time but elsewhere | Alerts on eligible pairs in edited arm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CRF 18 | 555 | 0 | 10 | 10 | 0 | 0 |
| CRF 28 | 489 | 37 | 5 | 1 | 1 | 37 |
| CRF 32 | 408 | 128 | 3 | 0 | 3 | 124 |
| All | 1,452 | 165 | 18 | 11 | 4 | 161 |

Each arm returned 1,521 pairs, including 69 with too little support. All 28 edited returns had support. At CRF 18, across five short clips the scan located every changed patch without flagging another pair. At CRF 32 it flagged **128 of 408** supported unmodified returns, and located none of the three changed patches. The rectangle positions vary by setting, so these numbers do not isolate the effect of CRF alone. Comparing the two arms after scoring showed that all four alerts at the wrong location were already present at the same frame numbers in the unmodified encodes. Of the [four prior false alarms](FLANK.md#what-survived-compression) on Portrait Quiet at CRF 32, only 86 still fired. Frames 79, 85 and 101 stayed clear.

### Texture and persistence

For diagnosis only, we took the patch with the largest absolute signed mean inside each of the 18 changed rectangles. Texture is the mean absolute difference between adjacent samples inside its six 4×4 cells, horizontal and vertical, in both decks. Persistence means at least one supporting pair had a same-sign bias at least half as large at those coordinates. The descriptive bands below did not control the detector.

| Mean edge size, luma levels | Changed returns | Persistent | Located by scan |
| --- | ---: | ---: | ---: |
| Up to 4 | 9 | 0 | 7 |
| Above 4 through 12 | 2 | 2 | 0 |
| Above 12 | 7 | 2 | 4 |

These small groups mix several sources and compression settings. They do not establish a texture threshold. Withholding alerted pairs would discard 165 good returns in the unmodified arm and 161 in the edited arm. **No veto was enabled.** No pairs were added or removed. The fixed benchmark and both binaries are unchanged.

## Reproduce

From this directory, the first command checks the [saved evidence](identity.json) against the prior controls without videos. For regeneration use the [same tools, cache, baseline observer and clock executable](FLANK.md#reproduce). Use absolute paths. The generator uses only the existing development AVC rows, checks the fixture hashes and both orders, reuses byte-identical deliveries, and compares Rust against independent NumPy calculations on the first, middle and last available windows of each distinct delivery.

```sh
set -eu
python3 -IB identity-tally.py
rustc --edition=2021 --test -Dwarnings -O identity.rs -o "$out/identity-tests"
"$out/identity-tests"
rustc --edition=2021 -Dwarnings -O identity.rs -o "$out/identity"
python3 -IB identity-check.py "$out/clock-pool" "$BUILD/ffmpeg" "$out/base" "$out/identity" \
  --cache "$CACHE" --verify identity.json
```

In each trial, edits contains the scored positions. Peaks holds alerts and the prior screen's four control positions where applicable. Each patch record contains x, y, signed sum, previous and following maximum same-sign sums, agreeing sample count, edge sum and score. Divide signed sums and score by 96 and edge sum by 288. A score above 288 before division raises an alert. The scorer records the strongest patch in the frame, the best fully inside the target, and the patch with the largest absolute mean inside the target. A zero score has no localization meaning. Omit the verification argument and its path to print the generated JSON.
