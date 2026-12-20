# Finding the missing half of a sequence

December 20, 2026 · Christi Kennedy · [FrameAlign bridge.7](https://github.com/groovybits/framealign/tree/4d86476f08d5eec51bcb75e60a303fe0d1d35a11)

The [sampling test](TILE-MOTION.md) recovered 135 of 800 clean pairs when only the even pictures survived. Can we improve that without assuming which half survived?

**Search both phases. Keep the result as a timing proposal.** Across 40 clean comparisons the released matcher found 257 of 1,600 pairs. A second search found another 1,150 with zero incorrect additions on those comparisons. That would raise clean recall from 16.06% to 87.94%. Changing one picture per clip before compression showed why directly accepting these matches would be unsafe.

## Procedure

1. Generate 80 distinct source pictures. Compress the full reference with x264 at CRF 23. Compress the 40 even or 40 odd source pictures at CRF 27 or 36. Ten procedural scenes, two phases and two compression settings give 40 comparisons. Each stream is numbered from zero at 30 fps. The 20 even controls repeat the original sampling test.
2. Run the released matcher. Decode the longer stream once for the experiment. Repack its even and odd pictures separately with FFV1, preserving the compression already present. Match each half against the complete shorter stream. The same Rust core handles every search.
3. Require at least six pairs in one phase and zero in the other. Map each half-index back to its original position with `i = 2 × half_index + phase`. Require a single offset `i − 2 × j` across the original and proposed pairs. Count only additions. Keep all previous pairs.
4. Repeat after mixing in 5% of the omitted adjacent picture before encoding. One test alters only position 20 in the 40-picture clip. A second alters all 40 positions. Even positions borrow from the next picture and odd positions borrow from the previous one. Each changed picture must differ from every source picture. These are deliberately hard negative controls for exact matching.

## Does the timing survive the edit?

| Shorter input | Eligible | Released correct | Released wrong | Extra correct | Extra wrong |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean | 1,600 | 257 | 0 | 1,150 | 0 |
| One blend in each clip | 1,560 | 249 | 5 | 1,129 | 29 |
| All pictures blended | 0 | 0 | 164 | 0 | 1,215 |

In each group, 38 of 40 comparisons yielded proposals. Every added pair landed on the expected time index. In the single-edit group, the proposed change would accept 34 of 40 deliberate blends, up from five. With every picture blended, no exact partner exists. The matcher still finds a convincing sequence. An independent exposure check must decide which pairs can be used for fidelity measurements.

These are generated, two-to-one sampling cases with a fixed phase. The results do not measure the general short-clip benchmark. The tests do not cover unknown sampling ratios, phase changes halfway through a clip, timestamp drift, interlacing or live operation. This experiment makes two extra batch searches. It does not claim bounded memory or modify the matcher, FFmpeg filter, output maps or defaults.

## Reproduce

Follow the [build instructions](BLEND-GRID.md#reproduce) at this revision. Run from the adapter checkout using the resulting CLI and FF variables. The 120 comparisons require 360 searches. Each one checks the standalone program and the Rust-backed FFmpeg filter in both directions, including pair indices, timestamps, distances and step counts. Phase selection and scoring run offline in Python. The verifier checks the original even-frame results and every new pair against the sampling schedule after the search.

```sh
set -eu
out=$(mktemp -d)
python3 -B test_stride.py "$CLI" "$FF" "$out/stride.json"
python3 -B verify_stride.py "$out/stride.json" residual-results/tile-cadence.json
cmp residual-results/stride.json "$out/stride.json"
```

[Per-pair additions](residual-results/stride.json) · [Search code](test_stride.py) · [Verifier](verify_stride.py)
