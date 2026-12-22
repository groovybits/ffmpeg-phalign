# Beta 3 · When encoder prediction looks like a blend

[v47 · Pooling four cells kept eight more Crew blends out of quality scoring](POOLING.md)

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v46 research

[Shared Rust code](https://github.com/groovybits/framealign/blob/8c1d0d9d139ffd75bd8d48ee2f9e8c681d6cbf37/regional/temporal_mix.rs) · [FFmpeg integration](https://github.com/groovybits/ffmpeg-phalign/blob/8974424e8b4e53ef5d4ece0bf34249e2715a6a88/BRIDGE.md) · [Earlier moving-tile result](TILES.md) · [Paired evidence](prediction.jsonl)

## The regression

The fixed benchmark missed a failure. On a clean AVC encode of Mobile with a maximum GOP of 10 frames, the blend screen excluded the pictures at 9, 19, 29 and eight more positions. Their differences pointed consistently in the direction of motion even though the source contained no blends.

We compared 10 AVC settings on the first 120 pictures of Mobile, each with a clean and an edited delivery. The edited one takes 12% of the following picture every fifth frame starting at 6, leaving frame 81 untouched. We varied GOP length, quality and B-frame count together. This exposes a failure under those settings without attributing the cause to one encoder variable.

The first 20 comparisons informed the correction. We then used 16 new comparisons on frames 120–239 of Mobile, Crew, News and Foreman with two other settings. These deliveries start edits at local frame 4 and skip frame 64. All 36 comparisons use both orders and both interfaces. Each counts once. The reserve sources remain untouched.

## Correct pairs protected

| Group | Build | Correct / eligible | Missed | Blends accepted / all accepts | Good pairs lost vs v43 |
| --- | --- | ---: | ---: | ---: | ---: |
| First 20 | v43 | 1,808 / 2,180 | 372 | 179 / 1,987 | 0 |
| First 20 | v44 | 1,755 / 2,180 | 425 | 142 / 1,897 | 53 |
| First 20 | v45 | 1,748 / 2,180 | 432 | 142 / 1,890 | 60 |
| First 20 | v46 | 1,808 / 2,180 | 372 | 142 / 1,950 | 0 |
| Later 16 | v43 | 1,587 / 1,744 | 157 | 151 / 1,738 | 0 |
| Later 16 | v44 | 1,551 / 1,744 | 193 | 130 / 1,681 | 36 |
| Later 16 | v45 | 1,551 / 1,744 | 193 | 129 / 1,680 | 36 |
| Later 16 | v46 | 1,569 / 1,744 | 175 | 129 / 1,698 | 18 |

Relative to v45, v46 restored 60 of 60 lost matches in the first group and 18 of 36 in the second. It added zero false accepts and removed zero existing matches. All 18 remaining losses are on the later Mobile clip at GOP 36, CRF 26 and zero B-frames. The edits there still cause some clean neighboring frames to be excluded. These results are separate from the fixed benchmark. The [checker](prediction.py) compares coordinates and exclusions as sets, validates the edit map and rejects any new blend or lost v45 pair.

[A follow-up on those 18 clean neighbors](ADJACENT.md) explains why the first proposed fix failed on two-way mixtures.

## How the check works

A blend can weaken fine texture and pull the center toward the average of its neighbors. We compare those two signals. In each 2×2 luma cell, we measure the difference between the decks in variation around the cell mean. We also take the second temporal difference, the previous plus the next picture minus twice the center, averaged across both decks.

We remove the part of that second difference explained by the next-minus-previous motion. We then compare the remaining component with the actual center residual. If that points toward smoothing on one deck while the fine detail suggests smoothing on the other, that frame supplies evidence against the blend interpretation. Swapping inputs reverses both signs. A tie supplies no counterevidence.

If at least two thirds of a window's supporting positions disagree this way, the window cannot withhold any pairs. This applies independently to both the full picture and the moving tiles. A different supported window may still exclude a pair. Texture can also change through noise, sharpening and resampling. This is a heuristic, and the 18 lost pairs show its limits.

## Fixed benchmark

The [full replay](v46.json) retained every v45 trace, including all 8,310 correct evaluation pairs, 8,572 correct development pairs and the [five additional Portrait Active exclusions](TILES.md). The 216 evaluation comparisons still have 44 accepted blends, 10,626 missed eligible pairs and zero wrong times. Precision is 99.47% and coverage is 43.88%. The 181 development comparisons still have 79 accepted blends and 18 wrong field times. The separate 1% Crew target still has two false accepts and two misses. Beta 3 remains open.

## Reproduction

From this directory, use the [benchmark environment and verified non-reserve cache](README.md). Each build folder contains framealign and ffmpeg. Use the pins for [v43](REPEATS.md), [v44](BLENDS.md), [v45](TILES.md) and v46 above. The first three commands check saved results without footage.

```sh
python3 -B -m unittest test_audit test_blends test_tiles test_prediction
python3 -IB prediction.py
python3 -IB curvature.py

out=$(mktemp -d)
python3 -IB prediction.py --cache "$CACHE" --v43 "$V43" --v44 "$V44" \
  --v45 "$V45" --v46 "$V46" --out "$out/prediction.jsonl"
python3 -IB prediction.py --cache "$CACHE" --v46 "$V46" --demo "$out/mobile"
python3 -IB replay.py --build "$V46" --cache "$CACHE" --out "$out/run"
python3 -IB curvature.py --run "$out/run"
```

The demo produces two local files and verifies the frame map and downstream VMAF count in both orders. With a maximum GOP of 48, CRF 22 and zero B-frames, v46 sends all 98 clean pairs to VMAF and keeps all 22 blends out. The previous build sent 76 clean pairs. This checks the pictures going into VMAF. The metric itself is directional.

The [other v45 controls](TILES.md#reproduce) also replayed unchanged with the v46 pair. To repeat those checks, substitute the v46 build directory for the v45 path while keeping the original option names. No footage or machine paths are required in the repository.
