# Can neighboring frames distinguish a blend from compression?

**Alpha 3 research · December 21, 2026**

**Follow-up.** [Restoring only the frame under test](RESTORE.md) left one of the four faint-blend alerts on a correct picture. The figures below use the earlier whole-interval control.

Following a 3 × 3 patch across three pictures helped most with moving color marks. A 3 × 3 grid across the full picture helped protect good matches when compression followed a moving edge. Very faint blends still often look like an ordinary encode.

The [previous replay experiment](REPEATS.md) left 1,204 correct and 77 modified proposals outside the released map. Our new diagnostic flagged 54 of those 77. Two flags pointed to the wrong location. **52 of 77 (67.5%) had supporting evidence**, including just two of 14 faint blends. No correct proposal was flagged. We keep the map and downstream quality scores unchanged.

## What we caught

| Authored change | Earlier proposals | Credited | Still unresolved |
| --- | ---: | ---: | ---: |
| 5% of a neighboring frame | 14 | 2 | 12 |
| 25% of a neighboring frame | 10 | 8 | 2 |
| Dissolve toward a different moment | 10 | 4 | 6 |
| Moving brightness mark | 3 | 2 | 1 |
| Moving color mark | 40 | 36 | 4 |
| **Total** | **77** | **52** | **25** |

A modified pair can be at the right time while containing a different picture. We measure whether we can identify that difference before quality scoring. These figures describe the 77 extra proposals only. The earlier screen had already excluded 307 ambiguous additions and withheld 45 legitimate ones. The new test cannot restore those 45.

**How much did motion help?** On the original set, measuring center chroma strength with a local change check flagged four correct proposals. Requiring the same location in both adjacent pictures correctly located 26 of 40 color marks. Allowing the patch to move up to six samples on either side located 36 of 40. Both adjacent-picture variants spared the 1,204 good proposals. The final moving test includes an additional check for one-sided color activity. The original weak-echo trial flagged three faint blends, one good proposal and five good released matches. The stricter check kept two of the faint signals and removed those false alarms.

## Expanding the test

All cases are generated 256 × 144 YUV420p at 30 fps, with H.264 compression. Each comparison runs in both directions and counts once. The fixtures reuse source frames across versions. They are regression tests and cannot estimate accuracy on an arbitrary program.

| Group | Comparisons | Good proposals flagged / tested | Modified proposals credited / present | 5% blends credited / present |
| --- | ---: | ---: | ---: | ---: |
| Prior six groups | 118 | 0 / 1,204 | 52 / 77 | 2 / 14 |
| [Pointer](blend_inputs.py) | 22 | 0 / 354 | 17 / 50 | 2 / 12 |
| [Diamond](blend_confirmation.py) | 14 | 0 / 84 | 4 / 17 | 0 / 10 |
| [Moving and stationary stripes](blend_last.py) | 8 | 0 / 225 | 0 / 48 | 0 / 43 |
| [Rotated stripes, swapped chroma, different CRFs and GOP](blend_validation.py) | 8 | 0 / 145 | 0 / 20 | 0 / 18 |
| **Total** | **170** | **0 / 2,012** | **73 / 212** | **4 / 97** |

On the expanded set the diagnostic caught 14 of 16 quarter blends, six of 27 dissolves, 46 of 52 color marks and two of four brightness marks. It caught one of six 9% blends and none of ten 3% blends. The last eight comparisons were held back for the final rule. They reuse the striped scene. The rule missed every modified proposal in that group.

**The released map is a separate check.** The same diagnostic flagged zero of 9,032 correct, uniquely identifiable released pairs with enough context. Another 640 good pairs lacked two neighbors on each side and were left untested. We checked the standalone Rust program against the Rust-backed FFmpeg filter in both input orders. Native PHAlign runs separately as a comparator. The diagnostic never changes a pair, a timestamp, a hint or a quality score. Both late-audio regressions and the four additional sound-assisted proposals from the unequal cuts survived.

## Why a 5% blend is hard

In two of the original 14 cases the decoded values at every authored change were identical to the matched clean encode. One of those two pictures was identical in all three planes. In six of 43 faint proposals on the striped scene, **all five decoded luma pictures** matched the clean version byte for byte. A brightness-only detector gets exactly the same input there. A difference elsewhere can also come from the encoder changing its prediction across pictures.

The [known-time control](blend_controls.py) runs the same probe at the authored times even when neither matcher proposed a pair. It covers the curved-path clean and edit comparisons and the four subsequent groups. It tests 4,728 unchanged positions with full context and flags none. These positions overlap the other checks. We keep the counts separate. For the 5% edits it credited 10 of 420 positions at known times. The next experiment should separate the cases where color still carries evidence from those where both brightness and color look like ordinary compression.

## How to read the experiment

1. [Recreate the existing two-slot search](blend_cases.py), including its replay and detail checks. Keep the released pairs and the new proposals separate. Validate the comparison in reverse. The detector receives no source labels, clean encode, mixture weight or event times.
2. [Read five consecutive decoded pictures from each input](blend_triplet.rs). Around the center and both immediate neighbors, compare overlapping 3 × 3 sample means on Y, Cb and Cr at each plane's own resolution. A same-sign local difference may be stationary or move within a six-sample radius. The outer two pictures provide temporal differences at the ends. The context can cross an edit. It never requires a neighboring proposal to be true.
3. [Measure evidence of a neighboring picture](blend_flags.py). Fit brightness differences against the preceding and following changes in the midpoint of both inputs. For a faint echo, look for a change that starts early on one side while the other side is still quiet. Subtract the preceding bias, check both time directions and require agreement across three centers. Scores here indicate possible modification. They do not recover the authored blend percentage.
4. [Check the nine regions](blend_grid.py). Sum absolute luma changes for each third of the width and height on both adjacent time steps. Protect a shared moving edge if both inputs exceed their regional median by more than 1,024 summed codes in that cell. A separate moving difference in an otherwise quiet neighborhood on one side can support a dissolve. Color evidence also needs a change of at least eight codes on one side and at most four on the other in the surrounding 5 × 5 area.
5. [Grade after prediction](blend_report.py). A localized flag earns credit only if its 3 × 3 footprint intersects an actual change on the same plane. A temporal fit can count for a blend or dissolve. Marks always require localization. Withhold credit if the same-time clean control also fires. Report whole-frame decoded equality and loss of evidence on the modified samples separately. The test fails if a final flag hits a good pair.

**Development order.** The first frozen rule flagged a correct released pair one frame before a blend on the pointer. A center check removed that error. On the diamond, the revised rule then flagged 21 correct released pairs near moving edges. The regional check removed those flags and also hid four earlier dissolves. Looking for a second moving patch brought all four back. On the striped scene, three correct proposals still triggered color flags. Checking actual movement in the individual color channel removed those three. We froze this revision before running the rotated variant. The first four rows of the table include development data.

The Rust probe uses two future pictures, about 67 ms of local context at 30 fps. The earlier search adds its own delay. The Python harness buffers clips. These tests establish neither end-to-end latency nor live memory use.

## Reproduce the checks

Follow the [pinned builds](README.md#run-the-comparison). Set `CLI` to the FrameAlign executable and `FF` to the corresponding FFmpeg build. Run from the ffmpeg-phalign repository root with Python 3.10+, NumPy, Rust 1.88+ and a regular FFmpeg with libx264 on the path. This run used FFmpeg 9.0.1, Rust 1.100.1 and NumPy 2.5.2. Encoder differences may change counts.

```sh
python3 -B crate-test/blend_run.py ../test-filter "$CLI" "$FF"
```

The [runner](blend_run.py) compiles the Rust checks and runs the unit tests before generating media. Allow about 2 GiB of temporary space. It removes the temporary directory on exit. The report shows `extra` proposals, `rust` released pairs and `known` authored positions separately. In per-case rows, `flag` counts all final alerts and `credit` counts verified detections. In lane summaries, `initial`, `centered`, `grid`, `second` and `final` show successive rules. The `center`, `fixed` and `near` fields there count chroma alerts. Zero-valued summary fields are omitted.
