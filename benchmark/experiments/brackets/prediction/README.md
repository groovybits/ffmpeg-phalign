# How much do GOP boundaries affect weak blends above tickers?

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

The v40 experimental matcher rejected **two of the eight** [remaining extra errors](../guard/) on exactly the same encodes, retaining **all 682** previously correct pairs. Six extra errors and six inherited errors remain. The standalone Rust CLI and Rust-backed FFmpeg `framealign` agreed in both input orders. The native `phalign` filter and default Beta 2 behavior are unchanged.

## What counts as a match

The reference contains 48 original pictures. The delivery drops sources 21–25, leaving 43 pictures. The lower strips differ. A deliberately blended picture is ineligible even if it falls at exactly the right program time. We check each correct coordinate, both output pictures and input reversal. Each coordinate counts once. The suites below reuse material and overlap.

| Test | Cases | Correct / eligible in both builds | False matches v39 → v40 |
| --- | ---: | ---: | ---: |
| [Unaltered centers](brackets.json) | 6 | 115 / 258 | 0 → 0 |
| [Fixed challenge with 114 mixed centers](brackets.json) | 36 | 682 / 1,434 | 14 → 12 |
| [One edit at a time, original nine](single.jsonl) | 9 | 282 / 378 | 6 → 4 |
| [Separate clean windows](single.jsonl) | 2 | 73 / 86 | 0 → 0 |
| [One edit each at other positions](single.jsonl) | 16 | 568 / 672 | 8 → 8 |
| [GOP 12 and 24, 72 mixed centers](extra.jsonl) | 18 | 402 / 702 | 30 → 30 |
| [GOP 10 and 20, 48 mixed centers](fresh.jsonl) | 12 | 420 / 468 | 37 → 37 |

On the fixed challenge, precision rose from 682/696 (97.99%) to 682/694 (98.27%). Coverage stayed at 47.56%, with 752 eligible pictures still unpaired. Both gains are in the Crew window starting at 48. Source 33 paired with delivery 28 had 1% of the preceding picture. Source 15 paired with delivery 15 had 1% of the following picture. Mixing the next picture into source 33 still fooled v40. When each edit was encoded alone, v39 already withheld the previous-picture version at 33. In that replay the two gains were the next-picture versions at 15 and 33. Indices start at zero.

## Prediction experiment

We selected the six edited files containing the eight errors and their four clean controls. Each row uses those same input samples, references, crops, timestamps, five-picture gap and edit labels. Only the H.264 delivery was encoded again. We used libx264 veryfast, one thread and CRF 23 except for the final diagnostic. We verified picture types, key positions and presentation times with ffprobe. Seven of the eight original errors were on B pictures and one was on an I picture.

| Delivery | Target errors / 8, v39 → v40 | All errors / 25, v39 → v40 | Correct / 405, both | Other pictures changed / 233 |
| --- | ---: | ---: | ---: | ---: |
| GOP 15, up to two B pictures | 8 → 6 | 8 → 6 | 266 | 146 |
| GOP 15, B pictures disabled | 7 → 6 | 12 → 11 | 278 | 142 |
| GOP 8 | 5 → 5 | 8 → 6 | 254 | 109 |
| GOP 60 | 5 → 5 | 7 → 7 | 262 | 163 |
| Forced IDR one picture before | 5 → 5 | 7 → 7 | 254 | 173 |
| Forced IDR at target | 6 → 6 | 8 → 8 | 260 | 171 |
| Forced IDR one picture after | 7 → 7 | 9 → 9 | 253 | 105 |
| All intra, CRF 23 | 6 → 6 | 12 → 12 | 277 | 17 |
| All intra, fixed QP 23 | 5 → 5 | 12 → 12 | 309 | 0 |

A forced IDR starts a new prediction chain. All files for a given window share the same forced positions, including the clean control. The last column counts unedited pictures with any changed decoded YUV sample compared to the corresponding clean encode. It includes rate-control effects. All-intra CRF still changed 17 unedited pictures. With fixed QP no unedited picture changed, yet five target errors remained. QP 23 and CRF 23 can give different quality and file sizes. These comparisons do not isolate a bitrate-independent effect of prediction.

Across the 90 comparisons, wrong acceptances fell from 83 to 78 with all 2,413 correct coordinates retained. These are repeated observations on ten inputs. Two errors persisted under **all nine settings** in v40, Crew 192 source 10 with a previous-picture contribution and Crew 48 source 33 with a next-picture contribution. Changing the encoder settings alone can hide an error and introduce another.

[Original maps](baseline.jsonl) · [New maps](trial.jsonl) · [Adjacent IDRs before](adjacent.jsonl) and [after the change](trial-adjacent.jsonl) · [Fixed QP before](qp.jsonl) and [after](trial-qp.jsonl)

## Which picture matters?

In a [decoded exchange](cross.jsonl), we moved just the suspect picture between each edited and clean delivery with no further lossy encoding. We preserved the display intervals, reset the delivery origin to zero and verified all ten unmodified replay maps. With v39, all eight altered pictures were accepted even with clean neighbors. With [v40](trial-cross.jsonl), six were accepted. Putting the clean picture in the altered sequence gave zero acceptances at the target in both builds. The clean controls already withheld these positions. This shows that the center samples can drive the decision. It does not prove which encoder operation produced them.

## The change and its limits

A one-percent contribution from a neighbor can move a rounded 8-bit value by one level when the two pictures differ by about 50 levels. Smooth coding error can pull the measurement in the opposite direction. The [Rust check](https://github.com/groovybits/framealign/blob/5dbcb70493ac5246220dc831799f144e89120154/regional/normalize/program/joint.rs) fits both neighboring pictures together. It requires positive, unequal evidence in the two directions, a sufficiently large fitted jump and support across 16×16 regions of sampled luma. It can only withhold proposed ticker additions inside a continuous run. It reads the same decoded frames as before, with no additional lookahead or encoder metadata.

Two early rules each lost a good pair, first with a forced keyframe and then with GOP 12. Those cases informed the final thresholds. The shifted GOP 10 and 20 windows were checked after freezing the rule. They reuse some source footage, and 37 of their 48 altered centers still passed. The observed gains apply to these specific encodes. Broader validation should prioritize the two persistent errors and previously accepted clean centers in other titles and codecs.

All [136 earlier comparisons](../../program/) reproduced the saved maps byte for byte, keeping 2,498 correct and zero wrong. Per-frame PSNR, SSIM and VMAF NEG from the FFmpeg graph matched direct measurements at [199 positions](../../program/v36/quality-ticker.json).

## Reproduce

To audit the saved evidence with Python 3.11+ and the standard library, run these commands in this directory.

```sh
python3 -IB ../../program/verify.py
python3 -IB ../guard/verify.py
python3 -IB verify.py
```

For media replay use the [benchmark build](../../../Dockerfile) and the following paired revisions.

| Directory | FrameAlign | FFmpeg adapter |
| --- | --- | --- |
| BEFORE | [460c6b4](https://github.com/groovybits/framealign/tree/460c6b44b0d239fbbeaebc4dfe7bb8fef883d60f) | [4af50a2](https://github.com/groovybits/ffmpeg-phalign/tree/4af50a2dc5f501e4888b2d4e63cd171c89bd9469) |
| AFTER | [5dbcb70](https://github.com/groovybits/framealign/tree/5dbcb70493ac5246220dc831799f144e89120154) | [89e104d](https://github.com/groovybits/ffmpeg-phalign/tree/89e104d7274f39ce4cc29f86a0fa8eb935f45a1a) |

Set BEFORE and AFTER to absolute paths containing `framealign` and the linked `ffmpeg` with libvmaf. Set CACHE to an absolute directory with the [checksummed CIF files](../../../sources.json) for Crew, Akiyo and Bus under the [source terms](../../../README.md). The [replay](replay.sh) uses NumPy, FFmpeg and ffprobe on PATH (9.0.1 for this run). Encoder changes can invalidate digest comparisons. It runs offline and requires a new output directory. The default disk reserve is 16 GiB plus scratch space. Set FLOOR_GIB to adjust it.

```sh
export BEFORE AFTER CACHE
sh replay.sh replay
```
