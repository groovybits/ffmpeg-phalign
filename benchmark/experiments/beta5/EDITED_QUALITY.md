# Does VMAF skip extra deliveries across edits?

On seven synthetic 24 to 30 fps conversions, both Beta 4 and the Beta 5 candidate scored all **328 expected picture pairs**. All 82 second copies and 11 inserted pictures stayed out of the quality graph. The results matched at every edit boundary, including the last picture before the edit and the first real picture after it.

| Rendition | Scored | Second copies excluded | Generated pictures excluded | Boundary pairs (A/B) |
|---|---:|---:|---:|---|
| Clean | 48/48 | 12 | 0 | — |
| Four originals cut | 44/44 | 11 | 0 | 19/24 → 24/25 |
| Alternate repeat phase | 48/48 | 12 | 0 | — |
| Phase change at midpoint | 48/48 | 12 | 0 | 23/29 → 24/30 |
| Inserted test pattern | 48/48 | 12 | 5 | 23/29 → 24/35 |
| Cut, phase change and insertion | 44/44 | 11 | 5 | 19/24 → 24/30 |
| One similar picture from another 48 fps generator | 48/48 | 12 | 1 | 23/29 → 24/31 |

Indices start at zero. The clean case kept 36 unique pairs and used the first appearance of each of the 12 repeated originals. Every other row uses the same first-appearance rule. The generator records source identities before H.264 compression. Both native programs have to produce the exact precomputed sequence. The [output checker](../cadence-repeat/outputs.py) also verifies each picture emitted by both FFmpeg pins.

For each case, the [script](edited_quality.py) feeds the distorted pictures to libvmaf first. An independent graph selects the target frames directly from the input files using the edit map. The largest absolute per-picture VMAF difference in the [recorded JSON](edited_quality.json) was 0.0 across both builds, both input orders, and both file and regional profiles with cadence recovery enabled. This is a check on which pictures reached VMAF. It says nothing about the visual quality of excluded frames.

## One known miss on a different source

A [separate diagnostic](source48.py) starts with a single 48 fps master, uses even pictures for the 24 fps reference, and inserts odd master picture 47 into the 30 fps rendition at slot 30. Both builds [returned 47 of 48 pairs](source48.json). Both left A13/B16 unanswered. Each kept A23/B29 and A24/B31 across the insertion and rejected the intervening picture. For every scored original the delivery had to be its first appearance, with the same VMAF score as direct selection. The omitted pair remains unresolved.

These short, correlated experiments are separate from the fixed release benchmark.

## Reproduce

Use Python 3.11 or newer, general FFmpeg with libx264 on the command path, and the two native build directories. Each needs the matching FrameAlign CLI and patched FFmpeg with framealign, framehash and libvmaf. The recorded run used FFmpeg 9.0.1. From this directory, set BETA4 and CANDIDATE to the respective paths and run the following commands.

```sh
python3 -IB edited_quality.py --baseline "$BETA4" --trial "$CANDIDATE" --out replay-edits.json
diff -u edited_quality.json replay-edits.json
python3 -B source48.py --baseline "$BETA4" --trial "$CANDIDATE" --out replay-source48.json
diff -u source48.json replay-source48.json
```
