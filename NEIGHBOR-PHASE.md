# When a blend ends but its motion signal continues

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/) · December 20, 2026

The [half-rate trace](GAP-TRACE.md) can find the right time in a video containing blended pictures. We tested whether the pictures omitted from a half-rate delivery can help identify those blends. The first three-position check looked clean in the original cases. In two fresh encodes it kept warning for two positions **after** a known edit had ended.

## A controlled example

A moving panel alternates between two sampling phases in separate tests. At slow index 10 we mix in 5% of a skipped neighbor. We mix 5% toward the opposite neighbor at indices 18–24. The inputs to the delivery encoder at 25 and 26 are identical to those in an unedited control. After H.264 encoding at CRF 25, those decoded pictures still differ from the clean encode.

| Phase | Changed YUV bytes at 25 / 26 | With `-g 1` at 25 / 26 |
| --- | ---: | ---: |
| Even | 46,544 / 45,436 | 7,022 / 0 |
| Odd | 48,226 / 47,585 | 6,095 / 29,493 |

Each decoded 256 × 144 YUV420P picture contains 55,296 bytes. Counts measure how many bytes changed, regardless of magnitude. All four ordinary observations exceeded the single-position warning thresholds. None of those four did with keyframes at every picture. Changing GOP structure also changes encoding decisions and bitrate. This comparison cannot isolate one codec mechanism. It shows why the last warning is an unreliable estimate of the last edited source picture. The clean control is used only for evaluation.

## A bounded test

For an observed 2:1 step with elapsed input times agreeing within 2 ms, take the fast stream’s previous, current and next thumbnails, plus the current slow thumbnail. Use packed gray, Cb and Cr at 32 × 32. Test 128 × 72 separately. The [Rust probe](https://github.com/groovybits/framealign/blob/3aa4dcce401bdff5cda999c20793aca1d8ae1190/neighbor_phase.rs) never receives the edit map.

1. Call the previous and next fast pictures minus their center `u` and `v`. The difference `v - u` gives direction. Remove its projection onto `v + u` to suppress changes common to both directions. Call the remainder `D`.
2. For the slow picture minus the fast center `R`, measure `2 dot(R,D) / dot(D,D)`. A pure blend toward one fast neighbor gives a signed estimate of the blend fraction when the two directions are separable. For an intermediate exposure absent from both streams this interpretation need not hold. A degenerate basis supplies no evidence.
3. Estimate residual power `N` as the median squared error per sample in the lower-motion half of the 8 × 8 tiles, floored at one. The support statistic is `abs(dot(R,D)) / sqrt(N dot(D,D))`. It is an empirical threshold, with no calibrated probability attached.
4. Flag a center when the absolute estimate reaches 1/64 and support reaches 8. In the strictest variant, require two consecutive observations on either side with the same warning direction and exact 2:1 steps. Score and hint sequences are processed separately. A hint cannot support a scored warning. The run check needs only the previous position, direction and count, with two slow ticks of look-ahead. The bridge itself remains a batch filter.

## Results and limits

All 60 comparisons are generated and counted once across both input orders. The bridge.11 CLI and Rust-backed filter agreed on accepted pairs, hints, distances, input timestamps and steps. We checked decoded output bytes against the input frames. Native PHAlign was run separately. No scoring behavior changed.

| Group | Eligible | Correct scored | Modified scored | Modified flagged by five scored positions | Correct flagged |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prior controls and blends | 948 | 403 | 10 | 6 | 0 |
| New fan, pan and small chroma target | 864 | 154 | 24 | 9 | 0 |
| Keyframe-only comparison | 144 | 144 | 8 | 0 | 0 |
| Additional panel tests | 276 | 153 | 20 | 12 | 0 |
| Total | 2,232 | 854 | 62 | 27 | 0 |

The single-position thresholds were tuned on the first 24 cases. We chose the five-position rule **after** seeing the next 24 cases and before testing the final eight panel comparisons. Those eight used two new seeds in an existing motion family and two quality settings. All 12 scored warnings in that group came from one seed. Overall 26 of the 27 scored warnings came from related panning patterns. The 27 warnings represent 27 distinct source positions. These experiments do not establish performance on broadcast material.

* The existing Rust map missed 1,378 of 2,232 eligible pairs and accepted 62 modified pictures among 916 pairs. Native PHAlign missed 2,021 of 2,232 and accepted zero modified pictures among 211 pairs. Four clock-only controls contribute 269 correct Rust pairs and all 211 native pairs.
* The single-position rule flagged 56 modified and 12 correct scored pairs. The three-position rule flagged 53 modified and six correct scored pairs. Both allowed nearby observations from the combined review path. Requiring agreement between the two grid sizes at the looser thresholds produced exactly the same counts as the loose coarse rule.
* Requiring five **scored** positions flagged 27 of 62 modified pictures and zero correct ones. Withholding only these would leave 35 modified pictures among 889 accepted, down from 6.77% to 3.94% wrong on this selection. This is a counterfactual. The probe cannot recover missing pairs and can miss pulses, run boundaries and quiet subjects. Only 568 correct scored pairs even had the immediate evidence for a center check.
* Of 967 unscored hints, 849 were correct and 118 were modified. A separate five-hint run flagged five modified positions and zero correct ones. The rule missed most altered hints, including all 34 from the prior half-rate mixture challenge. Keep timing hints outside quality scoring.

## Reproduction

[Recorded observations](neighbor-phase.json) · [Independent recount](verify_neighbor_phase.py) · [Generated video checks](test_neighbor_phase.py)

Run the recount from the filter research checkout with Python 3.10 or newer. It reconstructs edit schedules and checks the separate Rust run decisions without decoding video.

```sh
python3 -B verify_neighbor_phase.py
```

For video checks follow the [paired build instructions](BRIDGE.md#reproduce-the-build) and set `CLI` and `FF` as described there. Use the Rust revision below to include the standalone probe. It adds no runtime code to bridge.11. The generator needs NumPy, ffprobe and FFmpeg with libx264. Different codec or scaling versions can change results. The harness checks the 24 previously recorded maps against the original controls.

```sh
git -C ../framealign-core switch --detach 3aa4dcce401bdff5cda999c20793aca1d8ae1190
rustc --edition=2021 --test ../framealign-core/neighbor_phase.rs -o test-phase
./test-phase
rustc --edition=2021 -O ../framealign-core/neighbor_phase.rs -o phase
python3 -B test_neighbor_phase.py "$CLI" "$FF" ./phase new-phase.json
python3 -B verify_neighbor_phase.py new-phase.json
```

Each evidence row stores fast and slow indices followed by signed phase in parts per million and support in thousandths for the small and fine grids. `changed_bytes` compares each decoded slow frame with its corresponding clean encode, where available. `alerts` records the separate five-position check. The `five` row of the recount allows combined support for comparison. Only `separate` requires every position to belong to the same list.

## Follow-up on other motion

[Twenty-four additional H.264 comparisons](test_phase_motion.py) use zoom, orbit and rippling motion, both sampling phases, CRF 25 and 36, clean controls and a 5% neighboring exposure added to 11 pictures per modified clip. The same five-position diagnostic warned on **zero of 59** modified positions admitted to scoring and zero of 258 correct ones. It missed all 43 modified timing proposals too. The earlier result on pans does not generalize here. This remains an offline diagnostic. Reuse the probe and paths above.

```sh
python3 -B test_phase_motion.py "$CLI" "$FF" ./phase
```
