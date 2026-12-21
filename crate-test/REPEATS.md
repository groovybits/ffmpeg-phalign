# Which occurrence did we match?

[Ensomnia Labs](https://ensomnia.net/lab/) · [Release roadmap](https://ensomnia.net/lab/roadmap/) · [Run the experiment](#reproduce-the-checks)

**Alpha 3 research, December 21, 2026.** A program can play the same sequence twice. Both pictures can look right while one belongs to the wrong replay. We tested a way to flag that uncertainty and then look for small details that distinguish two similar takes.

On the final 14 generated comparisons the released Rust matcher found **1,048 of 1,380** unique source pairs (75.94%). Our experimental review retained 110 additional unique pairs for **1,158 of 1,380** (83.91%). It excluded all 64 ambiguous additions and withheld 11 valid additions. The latter all involved a small change of 38 luma codes. These comparisons reuse the same source family across edits and compression levels. They measure this particular task and give no estimate of typical field performance.

The experiments leave the scored map, installed programs and Alpha 2 release unchanged. We have no rule ready to add these proposals to quality scores.

## Correcting the replay labels

In the [earlier two-choice experiment](README.md#protecting-visual-matches-when-sound-edits-arrive-late), A36–51 appeared at both B36–51 and B52–67. Checking the picture ID alone credited either copy. The generator inserted the second copy. Tracking that edit separately identified 10 of 62 ambiguous proposals at the inserted occurrence, eight at CRF 29 and two at CRF 38. All 62 were already outside unique recall. This correction changes their interpretation and leaves the unique counts unchanged.

We also created two edit histories, one deleting the first of two identical sequences and the other deleting the second. Both produce exactly the same input samples, including sound. A decision can agree with one history and disagree with the other. We keep both labels for auditing and count the media once per encoder setting, using the first-deletion label. The [independent check](repeat_verify.py) verifies sample equality. A plausible time estimate alone cannot prove a unique source picture.

## How the check works

1. Start with the released CLI and Rust-backed FFmpeg map. Reuse the [two candidate slots](dual_hints.py) for unpaired positions. The first follows picture evidence. The second can use a sound hint. Compare with two visual choices at the same candidate budget. Check both input orders. No subsequent test can add a new cross-stream pairing.
2. [Scan each stream](repeat_scan.rs) for repeated spans of six pictures. Compare the mean of each 4 × 4 luma tile and its corresponding 2 × 2 chroma samples. At least three of five steps need a peak change of 16 or more on both occurrences. The conservative check requires peak differences at most 36 in luma and 32 in chroma. The sum of squared motion peaks, using the smaller step of the two occurrences, must exceed twice the sum of squared luma errors.
3. The signed-motion check also allows luma errors up to 64 when both occurrences change in the same direction at the same locations. For the two vectors of luma tile changes over five steps, require twice their dot product to reach 75% of their combined squared magnitudes. Compare lags 6–64 and 6–96. Include existing CLI replay warnings in every screen. Record possible conflicts with released pairs separately, keeping those pairs intact.
4. For a possible repeat, ask whether two consecutive released matches on each side, within 64 positions and clear of conservative flags, agree on one delay. Keep these as timing evidence. Proposals never serve as anchors for other proposals.
5. [Check the local difference](repeat_patch.rs) only on those timing candidates. Require a single reciprocal competing occurrence at the same displacement in both streams. Compare the earlier and later pictures within each stream. Search for a 3 × 3 patch at the same location that gets brighter or darker in both. The smaller shift must average at least 32 codes and be at least twice the strongest shared shift of the opposite sign. Require three consecutive agreements of the same sign including the candidate. The patch can move between frames.

The first detail test failed when the distinguishing mark itself prevented a second take from reaching step 5. The revised search allows up to four luma tiles above 64 when nominating a competitor for that step alone. The original repeat screen and the evidence needed to restore a proposal remain unchanged.

The Rust scan retains at most 97 previous tile descriptors plus the current descriptor at the widest setting. A lag of 96 plus five future pictures can delay resolution by 101 pictures, about 3.37 seconds at 30 fps. The Python harness buffers short clips and the patch test rereads samples. This is an offline test. It does not measure end-to-end live latency or memory.

## Results

Each row counts the two input orders once. A unique pair has the same original picture exactly once on both sides, with no authored modification. We score against the source before encoding. Recovery time counts delivery pictures until the next unique match, stopping at the next event. Zero means the first eligible position at the event was found. This is separate from processing time.

| Generated group | Comparisons | Eligible | Released Rust | Extra unique before screening | Extra ambiguous | Extra unique after 96-frame screen | Restored by revised detail check |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier diagonal | 24 | 1,866 | 1,043 | 469 | 0 | 469 | 0 |
| Earlier curved path | 22 | 1,434 | 798 | 275 | 62 | 273 | 0 |
| Meter and edits | 26 | 2,314 | 1,583 | 196 | 87 | 193 | 0 |
| Moving target | 20 | 2,000 | 1,660 | 122 | 41 | 105 | 17 |
| Crosshair | 12 | 1,032 | 911 | 66 | 53 | 23 | 14 |
| New dark detail and shifted starts | 14 | 1,380 | 1,048 | 121 | 64 | 28 | 82 |

**Development sequence.** We used the curved path to develop the conservative check and the meter to develop signed motion. The moving target was held out for the repeat screen, then used to develop the local check. The crosshair exposed the missed strong changes. We froze the revised rule before testing the final dark-detail family. The earlier groups are useful regression checks.

**What the extra history bought.** On the meter, the conservative check retained all 196 correct additions but left nine ambiguous. Signed motion at 64 retained 193 correct and left three ambiguous. Extending it to 96 removed those last three. On the moving target, the median wait after 18 events fell from eight pictures for released Rust to zero with the extra search and screen. The maximum stayed at nine. The search recovered the improvement in timing. The screen addressed ambiguity.

**Sound.** At CRF 38 on the two unequal meter cuts, the sound alternative added four unique pairs beyond the two visual choices with no unique losses. It found a unique pair ten pictures after the first cut, where video alone did not recover before the second cut. Both late-sound regression cases retained A49/B41. The final moving-target comparison used no audio redirections. One gain on a repeated synthetic scene cannot establish a general audio benefit.

**Remaining failures.** Across these 118 comparisons, the extra search produced 1,249 correct, 307 ambiguous and 77 modified additions. The revised screen and patch review retained 1,204 correct and zero ambiguous additions, withheld 45 valid ones and still let 77 modifications through. Those 77 include 40 chroma marks, three luma marks, 14 weak blends, ten quarter blends and ten dissolve positions. Of the 45 valid exclusions, 29 involved the weak crosshair and 11 the moderate dark detail. Five were in the earlier curved and meter cases.

The released maps themselves included 121 ambiguous and 235 modified positions. One ambiguous position selected the inserted copy. Applying the 96-frame screen directly to released pairs would also flag valid matches, including 12 in the moving-target comparisons. We leave that map untouched. Next, test the weak differences against clean compression controls and separate blends using neighboring decoded frames.

## Reproduce the checks

Use the [pinned source checkouts and programs](README.md#run-the-comparison). Set `CLI` to the standalone FrameAlign executable and `FF` to the matching FFmpeg build. The test also needs Python 3.10+, NumPy, Rust 1.88+ and a regular FFmpeg with libx264. Encoder versions can affect decoded results. Run from the repository root with assertions enabled.

```sh
set -e
out=$(mktemp -d)
for name in repeat_scan repeat_patch; do
    rustc --edition 2021 -Dwarnings --test "crate-test/$name.rs" -o "$out/tests"
    "$out/tests"
    rustc --edition 2021 -Dwarnings -O "crate-test/$name.rs" -o "$out/$name"
done
python3 -B crate-test/repeat_verify.py ../test-filter "$out/repeat_scan"
for group in diagonal curve new holdout; do
    python3 -B crate-test/repeat_check.py ../test-filter "$CLI" "$FF" "$out/repeat_scan" "$group" > "$out/$group.jsonl"
done
python3 -B crate-test/repeat_report.py "$out"
for group in prior detail followup; do
    python3 -B crate-test/repeat_detail.py ../test-filter "$CLI" "$FF" "$out/repeat_scan" "$out/repeat_patch" "$out" "$group" > "$out/$group.jsonl"
done
python3 -B crate-test/repeat_report.py "$out" --detail
```

[Main harness](repeat_check.py) · [Meter](repeat_inputs.py) · [Moving target](repeat_holdout.py) · [Crosshair](repeat_detail_inputs.py) · [Dark detail](repeat_followup.py) · [Detail comparison](repeat_detail.py) · [Count checks](repeat_report.py)

The six-value vectors contain unique, wrong-picture, modified, ambiguous, other-copy and shifted-modification counts. The last two are subsets. Restored vectors omit shifted modifications. The three slot counts give first choices, second choices and audio redirections across both orders. The extra repeat scans and patch reads have their own cost. They leave the number of candidate pairs unchanged.

The harness checks CLI and Rust-backed FFmpeg indices, presentation times, distances, steps, gap hints and output bytes, then swaps inputs. Native PHAlign runs separately. The independent NumPy implementation checks both Rust scan modes on raw generated samples. H.264 reference CRF is 20. See each generator for delivery settings, cuts and repeat labels.
