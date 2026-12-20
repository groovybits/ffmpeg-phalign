# Which copy of a frame are we measuring?

Christi Kennedy · Ensomnia Labs · December 20, 2026

A replay in one stream can give a quality filter the right picture from the wrong occurrence. I added an optional check to the [shared Rust matcher](https://github.com/groovybits/framealign/blob/ecd5b6006549ad84918df5dfd92e2050d0aef7ec/replay.rs). The standalone program and the FFmpeg `framealign` filter now withhold a pair when either input contains a competing run of similar pictures in motion. The native `phalign` filter stays unchanged.

## Measurements

I encoded each source at H.264 CRF 22 and each comparison at CRF 24 and 38. I ran the same files with the check off and on. A unique pair must point to a source ID occurring exactly once in each input. A pair with the right ID but several possible occurrences is counted separately. Each row counts the forward order once.

| Group | Comparisons | Unique correct / eligible, both settings | Ambiguous before | Ambiguous after | Correct lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous shot tests | 16 | 1,326 / 1,328 | 80 | 0 | 0 |
| New motion, cut, hold, insert and replay cases | 28 | 1,816 / 1,816 | 88 | 30 | 0 |
| Same background with different action | 4 | 384 / 384 | 0 | 0 | 0 |
| Repeated block beyond the local window | 2 | 148 / 148 | 80 | 0 | 0 |
| Held-out rotating scene | 8 | 513 / 592 | 25 | 5 | 0 |
| **All** | **58** | **4,187 / 4,268** | **273** | **35** | **0** |

The share of emitted pairs with a unique correct source rose from 4,187/4,460 (93.88%) to 4,187/4,222 (99.17%). There were no wrong source IDs in either run. Unique recall stayed at 98.10%, with 81 opportunities missed. Of 273 ambiguous pairs, 238 were withheld. All 35 remaining ambiguous pairs occurred at CRF 38.

On the first 46 development comparisons, an eight-picture, two-level luma RMS limit withheld 192 of 248 ambiguous pairs. Six-picture replays were too short. I lowered the minimum to six pictures and allowed up to four levels RMS while retaining the motion test. The new setting withheld 218 of the same 248. I then checked the fixed rule against a separate rotating scene. It withheld 20 of 25 ambiguous pairs there. That single scene accounted for 79 of the 81 missed unique pairs. These are generated examples, with the same edits repeated at two encoder settings. They do not estimate performance across programs or codecs.

## Decision rule

1. Search each input separately at offsets of 6–96 frames. For a more distant repeat, use an equal-length recurring shot to nominate a comparison. A similar shot alone never removes a pair.
2. Compare 8 × 8 color thumbnails at each position. Require mean absolute differences of at most four levels in luma and two in each chroma plane. Check the luma RMS difference on the 16 × 16 grid too.
3. Both sequences must move at every step. The change must exceed twice the larger of the two endpoint RMS errors. Mark both occurrences only after six consecutive qualifying pictures.
4. Withhold affected pairs, then recompute the output steps. The CLI records `possible_replay` on both sides of each withheld pair. Decisions about [a deletion and a hold](COMPOUND.md) remain a separate timing experiment.

The check can miss stationary holds, partial distant repeats or changes in speed. Very similar takes can still look like copies. Leave it off when the aim is to compare every occurrence. This remains a batch filter.

## Reproduce

Use the [bridge.9 build](BRIDGE.md#reproduce-the-build) and set FF to the resulting FFmpeg executable. The original harness uses Python 3.10 or later, NumPy, FFmpeg with libx264 and the two generated scene families in this directory. Encoder differences can change results. The second command checks the published counts and edit maps with the Python standard library alone.

```sh
python3 -B test_replays.py ../framealign-core/target/release/framealign "$FF" rerun.json
python3 -B verify_replays.py replay-results.json
cmp replay-results.json rerun.json
```

[Generator and test](test_replays.py) · [Original scenes](scene_inputs.py) · [Frame IDs and decisions](replay-results.json) · [Independent recount](verify_replays.py) · [CLI and filter examples](https://github.com/groovybits/framealign/blob/ecd5b6006549ad84918df5dfd92e2050d0aef7ec/FFMPEG.md#screening-replays-before-scoring)

For both input orders the test checks identical guarded pairs, hash distances, original timestamps and cadence steps. It compares the raw Y, Cb and Cr output bytes of each retained FFmpeg picture with the corresponding decoded input. Turning on the guard may only remove pairs. No unverified pair can enter a quality score through this option.
