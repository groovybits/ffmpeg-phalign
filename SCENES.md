# Can a scene tell us which frame to trust?

December 20, 2026 · [Rust implementation](https://github.com/groovybits/framealign/blob/2babddc4444146a2c67f782b36a7a01033057fb1/scenes.rs) · [Generated shots](scene_inputs.py) · [Test](test_scene_overview.py) · [Counts by case](scene-results.json)

The optional scene report helped identify pairs where the same pictures appeared twice. It also gave a strong scene link between two inputs that shared no original pictures. Keep that distinction when reviewing quality measurements.

## Results

Eight generated scenarios each ran twice using H.264 CRF 22 for the reference and CRF 24 or 38 for the other side. Both input orders were checked and counted once. The two levels reuse the same edits and reference. The tests include fast motion, a single-frame flash, a three-picture shot, a long lead, a similar composition, an insertion, a repeated two-shot block and alternating source frames.

| Observation | Result |
| --- | ---: |
| Correct first picture of a new shot across both inputs | 60 of 60 |
| Additional cuts | 0 |
| Repeated shots detected after the first occurrence | 4 of 4 |
| Recurring two-shot blocks | 2 of 2 |
| Extra intervals bracketed by unique neighboring shots | 8 of 8 |
| Unique shot links | 36 |
| Uniquely correct frame pairs | 1,326 of 1,328 |
| Emitted frame pairs with ambiguous occurrences | 80 |
| Ambiguous pairs flagged by recurring shots | 80 of 80 |
| Uniquely correct pairs flagged | 0 |

In the repeated-block edit, frames 36–75 reappear at 106–145 in the reference. The other video has just one occurrence. Both copies in the reference receive a recurrence flag. The single occurrence on the other side has no unique peer. The interval is consistent with a possible extra segment. A repeated show opening, replay or station bumper can give the same signal as an advertisement.

The separate experiment of filling every equal-length linked shot by local frame number added two correct candidates at the flash, and 36 wrong candidates across the alternating-frame tests. The latter share imagery and motion but come from disjoint even and odd positions. This experiment is restricted to the test. The output matcher never accepts a pair on scene evidence alone. These small controlled results do not measure broadcast accuracy, gradual transitions or ad classification.

## Use the filter

Follow the [paired build](BRIDGE.md#reproduce-the-build) and set `FF` to the research executable. The native `phalign` filter remains unchanged. Add `scenes=1` to the Rust-backed `framealign` filter. The default is off.

```sh
"$FF" -i left.mkv -i right.mkv -filter_complex \
  '[0:v][1:v]framealign=scenes=1:relock=1:texture=1:blend_guard=1:context=1[r][c];[r]metadata=mode=print[m]' \
  -map '[m]' -map '[c]' -f null -
```

When both inputs contain pictures the log lists the start and exclusive end of each shot, even when no frame from it survives. Side 0 is the reference. Each emitted frame carries both sets of `lavfi.phalign.` keys. Use the prefix `reference_` or `candidate_` with `scene`, `scene_start`, `recurring`, `repeat_of` or `peer_scene`. A missing index is −1. A recurring shot warrants review. It is possible for a correct match to lie in a repeated shot.

The paired [CLI and offline viewer](https://github.com/groovybits/framealign/blob/2babddc4444146a2c67f782b36a7a01033057fb1/SCENES.md) provide fingerprints, cut evidence, repeated blocks and extra ranges. Both paths use the same Rust implementation. The filter still waits for both inputs to end. One following picture can confirm a boundary, but a shot needs to end before its five samples are known. Repeat detection looks back 64 shots. Cross-input links require a bounded whole comparison.

## Reproduce

From this checkout after the build, use Python 3.10 or newer, NumPy and FFmpeg with libx264 on the command path. The fixture encoder is separate from the patched executable. Encoder versions can change counts. The recorded run used FFmpeg 9.0.1.

```sh
python3 -B test_scene_overview.py ../framealign-core/target/release/framealign "$FF" > observed.json
cmp scene-results.json observed.json
```

The test checks the CLI with scenes disabled and enabled, single-input output, transposed pair maps, scene metadata on matched pictures, and both filter logs. Targets come from source indices and the edit list. Repeated identities are excluded from the unique denominator and counted separately. Labels and source positions are generated locally.
