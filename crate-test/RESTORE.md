# Does an alert belong to this picture or its neighbors?

Christi Kennedy · Ensomnia Labs · Alpha 3 research

The [earlier comparison](BLENDS.md) replaced the entire blend with a clean encode. Four of 97 faintly blended proposals triggered alerts. We now change just the center source frame and leave all other frames, including any adjacent blends, in place. **Three alerts disappeared. One persisted on a correct picture.** This rules out using that detector alone to reject scored pairs.

## Changing one frame

For each proposal, restore the center to its unmodified source picture before encoding. Re-encode the entire delivery with the same single-thread H.264 settings and audio. Verify that precisely one input picture changed. Compare decoded Y, Cb and Cr for the center, the surrounding five-picture window and the complete clip. Run the frozen diagnostic in both orders at the same time coordinates. This is a controlled experiment on generated media. The matcher does not have access to a clean control during ordinary use.

| Effect of restoring one center | Original curved path | All previous 5% proposals |
| --- | ---: | ---: |
| Brightness changed at the center | 11 | 67 |
| Only color changed within the five-picture window | 0 | 22 |
| Entire decoded clip identical | 3 | 8 |
| Total | 14 | 97 |

The first column is a subset of the second. The 97 positions came from 18 comparisons in five groups. In all eight identical cases the same position remained an extra proposal after restoration. A detector that sees only those decoded pictures cannot separate the two source histories, even if it looks to the end. This conclusion concerns the sampled decoded planes, not the encoded bitstream.

Both curved-path alerts cleared on restoration. The persistent alert came from the pointer sequence with 5% previous-picture mixing at CRF 26, delivery position 60, counting from zero. The restored pair was in the released map. The diagnostic is outside that map, so it removed no good pairs. It would have flagged this good pair if applied there.

## Fresh check

We also forced measurements at every edited position in [a moving color chart](restore_inputs.py), including positions that neither matcher proposed. A brightness marker moves independently. Two blocks mix in the previous or next picture, across a shared deletion, at CRF 27 and 37. Half the runs alter color alone before encoding. Of 64 edited centers, 37 showed changes only in color within the window and 27 had a brightness change at the center. **None of the 64 triggered the existing detector.** These 64 positions use a different sampling rule from the 97 proposals.

On these four files the released Rust matcher recovered 80 of 268 eligible pairs and missed 188. Of 114 returned pairs, 34 were altered at the correct time and none were at the wrong time. Native PHAlign emitted no pairs. The unscored recovery search added 121 correct and 23 altered proposals. Counting only index disagreements would hide the altered pictures.

## Reproduce

Use the [pinned builds and dependencies](BLENDS.md#reproduce-the-checks). From the repository root run

```sh
python3 -B crate-test/test_blend_restore.py
python3 -B crate-test/blend_restore.py ../test-filter "$CLI" "$FF" > restore.jsonl
```

The [runner](blend_restore.py) checks standalone and Rust-backed FFmpeg maps, timestamps, distances, steps and output bytes, and collects native results on each initial input pair. For restored inputs it repeats the map checks on identical clips and persistent or new alarms. It evaluates the probe on every restored center in both orders. It reports alert states as (before, after). Generated media stays in temporary storage. Encoder changes may affect the counts.

The next useful comparison is whether directional changes on the two color planes can identify weak mixtures while sparing restored centers. A change between two encodes establishes that some evidence survived. It does not by itself identify the edit.
