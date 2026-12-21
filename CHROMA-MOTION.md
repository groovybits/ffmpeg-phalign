# When the color of a graphic gives away a timing error

Christi Kennedy · Ensomnia Labs · December 20, 2026

A moving mark can change Cb and Cr while the Y plane stays identical. The [previous experiment](REGION-FUSION.md) used luma to choose where to look. This [Rust diagnostic](https://github.com/groovybits/framealign/blob/52783355dc7aedee23a2734f37d8cbb44c342a91/chroma_probe.rs) chooses regions independently on each plane. It can flag an existing match or suggest a missing one. Both outputs stay separate from the scored map.

**Existing errors.** On four comparisons of opposite ticks with both color planes moving, the shared matcher paired 256 pictures with the wrong tick. The new check flagged **248 of 256 (96.88%)**, including 124 of 128 on a new orbit scene. The eight unflagged pairs were the first and last pictures of each comparison. Requiring three consecutive warnings with the same direction flagged 240. Neither check flagged a correct pair in this study.

The warning specifically needs two changing color planes. With just one moving, it flagged **zero of 253** wrong opposite-tick matches. It also left every existing blend error untouched. Across all 168 generated comparisons, the single warning covered 248 of 3,024 wrong pairs (8.20%). This difference limits what can be inferred from the four opposite-tick comparisons.

## Finding missing pairs

The full-length tests retain both ticks of every luma-identical pair. Each scene contributes two encodes of 128 frames. The shared matcher returned no pairs in these four cases. Each row below is a separate candidate rule. Entries are correct / wrong. No candidate hit an ambiguous copy in these four cases.

| Evidence | Moving strip, 256 eligible | New orbit, 256 eligible |
| --- | ---: | ---: |
| Whole-frame YUV | 202 / 9 | 254 / 0 |
| Whole and luma-selected areas | 157 / 6 | 162 / 0 |
| Whole and Cb-selected areas | 224 / 0 | 256 / 0 |
| Whole and Cr-selected areas | 224 / 0 | 256 / 0 |
| Both color planes pick the same distinct position, with neighboring changes checked | 248 / 0 | 218 / 0 |
| Center of three consecutive such positions | 239 / 0 | 162 / 0 |

**Why recovery stayed experimental.** Over the first 144 comparisons, the neighboring-change check proposed 471 correct and no wrong pairs. But most of the original blend failures had already been accepted, leaving few opportunities for a recovery test to make that mistake. I added 24 cases with mixtures directly inside unresolved runs. The rule then proposed 1,294 correct and **302 wrong** pairs. All 302 involved 5% mixtures, including 17 on intermittent edits. Requiring three consecutive positions still left 101 wrong proposals.

## What was measured

The first 118 cases reuse the preceding schedules and verify every shared map, global YUV proposal and luma-selected YUV proposal. The orbit follows a different path in a steady-luma panel beside a moving background and a fixed logo. Controls include two unrelated programs with identical chroma and logo, and variants that silence one chroma plane. The last 24 comparisons blend each picture with the other member of its luma-identical pair at 5%, 15% or 25%. The edit affects either all pictures or positions 32–38 and 72, zero-based. Edited pictures have no valid exact ID.

| Existing matcher | Missed / eligible | Wrong / emitted | Correct | Ambiguous copies |
| --- | ---: | ---: | ---: | ---: |
| Rust CLI and Rust-backed FFmpeg | 3,069 / 5,308 (57.82%) | 3,024 / 5,341 (56.62%) | 2,239 | 78 |
| Native PHAlign with SADD, window 32 | 3,510 / 5,308 (66.13%) | 3,005 / 4,826 (62.27%) | 1,798 | 23 |

These fixtures concentrate on failure cases and include clips with zero eligible pairs. The percentages describe this stress test only. No accepted pairs changed and no correct pairs were lost. The CLI and Rust filter agreed in both input orders on all 168 comparisons, including distances, original timestamps, steps and full output pixels. Native PHAlign was checked separately in both directions. Each comparison counts once.

## How the test works

1. Split each 32 × 32 plane into 16 regions. Independently choose up to four per plane and per input using the stronger change to either neighbor, after subtracting the region's mean change. Require at least four levels RMS. Keep the same 96-position, eight-bit whole-luma shortlist for recovery. Compare the same YUV absolute-difference ranking under each spatial selection.
2. For a distinct proposal require reciprocal, unique Cb and Cr winners at the same position. Each channel needs a real runner-up, at least a one-level lead, at least a twofold separation and no more than four levels mean absolute error. Only ambiguous endpoints compatible with the existing map are eligible.
3. Check common active regions on each color plane. Require local Y change within three levels RMS on both steps in both clips. For recovery require aligned changes toward each neighbor, at least eight levels RMS of color movement, residual RMS within a quarter of each change and projected displacement within 1/12 frame on both sides.
4. Check existing matches separately. Project the color difference onto the step toward the next picture on one input and from the previous picture on the other. Test the opposite direction too. Both planes must independently place both projections between one quarter and three quarters of a step in exactly one direction. Skip endpoints. This tests a possible timing conflict without asserting which frame should replace it.

Each center check needs one neighbor per side. Checking three centers needs two. The diagnostic still uses the batch matcher and stores both clips.

## Reproduce

[Fixture generator](test_chroma_motion.py) · [Frame maps and votes](chroma-motion.json) · [Independent recount](verify_chroma_motion.py) · [Probe entry point](https://github.com/groovybits/framealign/blob/52783355dc7aedee23a2734f37d8cbb44c342a91/region_probe.rs)

Use the [bridge build](BRIDGE.md#reproduce-the-build) with CLI and FF set as shown. The probe revision adds offline experiments to the same scoring code. The recount needs only Python 3.10 or newer.

```sh
python3 verify_chroma_motion.py
git -C ../framealign-core switch --detach 52783355dc7aedee23a2734f37d8cbb44c342a91
rustc --edition 2021 --test ../framealign-core/region_probe.rs -o chroma-tests
./chroma-tests
rustc --edition 2021 -O ../framealign-core/region_probe.rs -o chroma-probe
python3 test_chroma_motion.py "$CLI" "$FF" ./chroma-probe new-chroma.json
cmp new-chroma.json chroma-motion.json
```

The generator selects `--chroma`. Each vote records the two frame indices and a bit mask. Weights 1, 2, 4 and 8 identify whole, Y-selected, Cb-selected and Cr-selected YUV proposals. Weights 16 and 32 identify distinct color and neighboring-change proposals. Weights 64 and 128 flag an existing match, individually and at the center of a consistent run. The recount checks edit maps, counts and membership. Regeneration checks the pixel evidence. Tests use 256 × 144 YUV420P at 30000/1001 fps, single-thread x264 veryfast at CRF 22 versus 28 or 39. Different encoder builds can change the results.
