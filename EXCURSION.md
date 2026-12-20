# When a repeat hides a deletion

A repeat and a nearby deletion leave the same number of pictures on each timeline. A 13-frame motion comparison can still favor the original offset even when a few pictures inside the window have shifted. In the generated fish scene at CRF 20, both input orders agreed on the same bad pair.

| Candidate index | 38 | 39 | 40 | 41 | 42 | 43 | 44 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Actual source | 38 | 39 | 39 | 40 | **41** | 42 | 44 |
| Previously accepted source | 38 | — | — | — | **42** | — | 44 |
| Accepted after review | 38 | — | — | — | — | — | 44 |

The second copy of 39 shifts the sequence. Skipping 43 brings it back. At candidate 42, comparing source 41 in place of 42 lowers squared luma error from 536 to 395 in the grid of summed samples. The same one-frame shift also wins at 40 and 41. At the return to the old offset, the observed jump looks more like the change from 42 to 44 than the change from 43 to 44. The check flags a conflict. It keeps 75 of 78 eligible pairs and leaves three unresolved.

## What runs in both programs

[The Rust core](https://github.com/groovybits/framealign/blob/ad7ccc64f85477c69cb983ea6348d89f459e7707/excursion.rs) runs after mixture screening under `--context` in the CLI and `context=1` in the FFmpeg filter. There are two related questions.

1. Could a match inside the shift belong to a different source frame? Look for a nearly repeated picture and a better one-frame path back to that hold. Require an improvement of at least 20% at the questioned picture and over the competing path together.
2. Could an accepted picture itself be one of two copies? Look for a sudden decrease in motion and two consecutive comparisons favoring the shifted path by more than a factor of two.

In either case the first return to the old offset must show a convincing two-frame jump. Test both sides of the match and both input orders, using existing luma grids within 12 positions each way. The CLI labels the gap `conflict` on both sides. The filter omits the disputed pair. Neither adds a substitute or a blend label. The new check uses constant additional space. The complete adapter still waits for both inputs to finish.

An early version mistook a codec stall for a hold. A second failure emerged after varying the edit location. The skip itself could look like a hold in the opposite input. That cost three genuine matches on the original scenes. Checking the jump magnitude restored two. Requiring each component change to reach at least a quarter of the jump magnitude restored the third.

## Paired measurements

The [test](test_excursion.py) compares bridge.5 and bridge.6 on the same encoded files. For each version, check the two CLI input orders. For bridge.6, compare the filter against each CLI map including distances, both source timestamps and cadence steps. Count each comparison once. Each 80-frame reference contains 80 distinct, procedurally generated pictures. A single repeat and a single deletion leave 78 unique source IDs. Exclude both copies of the repeated ID from eligibility. A match to either copy of the right source ID counts as ambiguous. A different source ID counts as wrong. Both categories are included in the accepted denominator.

Each row combines six clean comparisons and 156 edits. Test a hold first and a drop first. At position 40 shift one, two, three, four or six unique pictures. At positions 13, 27, 54 and 65 shift two or four. Encode the reference with FFV1 and the candidate with single-threaded H.264 at CRF 20, 31 and 39. Reusing the same source at different settings makes this a stress test.

| Scenes | Misses / eligible | Wrong / accepted before | Wrong / accepted after | Repeated copies | Correct lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fish and drafting wheel | 5,551 / 12,648 | 6 / 7,104 | 1 / 7,099 | 1 → 1 | 0 |
| Marble and arcade | 4,067 / 12,648 | 0 / 8,595 | 0 / 8,581 | 14 → 0 | 0 |
| Leaves and spindle | 4,626 / 12,648 | 0 / 8,024 | 0 / 8,022 | 2 → 0 | 0 |
| Sorter and canopy | 4,367 / 12,648 | 2 / 8,288 | 2 / 8,286 | 5 → 3 | 0 |
| All eight scenes | 18,611 / 50,592 | 8 / 32,011 | 3 / 31,988 | 22 → 4 | 0 |

The check withheld **5 wrong matches** and **18 ambiguous copies**. It added no pairs and lost no correct ones. Wrong matches fell from 0.025% to 0.009% of all accepts. Counting ambiguous copies as unsafe too, 7 of 31,988 accepts still need to be withheld.

Across the 24 clean comparisons, both versions found 1,279 of 1,920 eligible pairs with no errors. Across the 624 edited comparisons, both found 30,702 of 48,672 eligible pairs. The miss rate over all comparisons stayed at 36.79%. These experiments measure safer selection. Recovering more pictures remains open.

The fish and drafting wheel supplied the initial cases. The [marble and arcade](held_edits.py) revealed the ambiguity at the edge of a gap. The [leaves and spindle](confirm_edits.py) were first checked before the last jump-strength change. The final rule was frozen before reviewing these edit scores on the [sorter and canopy](confirm_motion.py). Those two scenes were used in earlier blend work. These numbers apply to the generated edits only.

### What still fails

In the canopy scene, dropping source 40 first at CRF 31 leaves candidate 40 carrying source 41. On two versions of that edit the compressed candidate is actually closer to source 40 in the luma grid. The alignment has just four or five accepted pairs in 80 pictures. Another wrong match in the fish scene at position 27 has no nearby match on the far side. All three wrong matches and the four remaining ambiguous copies occurred with a deletion first. The next test will compare changes across this boundary even when the center picture favors the wrong index.

The [reference comparison](parity-context.json) still has 3,248 correct of 3,359 eligible and one wrong. The 11 gap and cadence comparisons still have 870 correct of 870. The previous 180 clean and mixed comparisons were unchanged. Weak blends remain a separate failure.

## Reproduce

From the paired FFmpeg checkout, follow [the build instructions](BRIDGE.md) and set `CLI` and `FF` to the two new executables. Use a separate, clean checkout for the older CLI. These measurements used FFmpeg 9.0.1, FFV1, libx264 and NumPy 2.5.2. Encoder versions can affect the numbers. The output files must be new.

```sh
git -C ../framealign-core worktree add --detach ../framealign-bridge5 c46df51146070f40aafa4dcf42965feb8c00ad83
cargo build --manifest-path ../framealign-bridge5/Cargo.toml --release --locked --offline
OLD=../framealign-bridge5/target/release/framealign
python3 -B held_edits.py
python3 -B confirm_edits.py
python3 -B test_excursion.py "$OLD" "$CLI" "$FF" fixed.json
python3 -B test_excursion.py "$OLD" "$CLI" "$FF" positions.json --positions
for setname in held confirm extra
do
  python3 -B test_excursion.py "$OLD" "$CLI" "$FF" "$setname.json" "--$setname"
  python3 -B test_excursion.py "$OLD" "$CLI" "$FF" "positions-$setname.json" "--$setname" --positions
done
python3 -B test_bridge.py "$FF" "$CLI" --enhanced --context
```

See [the summary and every changed or unresolved acceptance](excursion-summary.json). Only the scorer sees the source labels.
