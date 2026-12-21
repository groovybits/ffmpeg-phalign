# When should a file trigger a wider search?

Christi Kennedy · Ensomnia Labs · Alpha 3 research

The [routing experiment](gap_policy.py) tries local tracking first. It asks for a second comparison with relock only when a seekable file pair has an unmatched interval with room for at least four pictures on **both** sides. That includes a failure to find the initial offset. Four pictures are needed to propose a distant reciprocal run in the current Rust recovery code. Extra material on only one side does not justify a retry when all common pictures are already covered.

The policy always declines a retry when marked live, nonseekable or off. These are test inputs to a decision function. We tested the routing rule on files and separately checked those bypass conditions. There is no new installed flag, automatic live mode or change to scoring.

## Generated controls

| Scenario | Eligible pairs | Local | Retry | Proposed |
| --- | ---: | ---: | --- | ---: |
| Same inputs | 120 | 120 | No | 120 |
| Extra ending | 120 | 120 | No | 120 |
| 1,200 pictures before the common sequence | 120 | 0 | Yes | 120 |
| 1,200 pictures inserted after 40 | 120 | 40 | Yes | 120 |
| Same insertion with H.264 delivery | 120 | 40 | Yes | 120 |
| Two insertions of 500 and 700 | 120 | 28 | Yes | 120 |
| Four pictures after the insertion | 120 | 116 | Yes | 120 |
| Three pictures after the insertion | 120 | 117 | No | 117 |
| Different programs | 0 | 0 | Yes | 0 |
| **Total** | **960** | **581** | **6 of 9** | **957** |

The nine comparisons reuse a source sequence. Both input orders agreed. No previously correct pairs were lost and no incorrect pairs were returned on these generated controls. The missed tail illustrates the cost of requiring enough evidence. The disjoint control triggered an unproductive retry. The rule cannot detect a continuous run of wrong matches with no gap.

The second comparison uses the existing Rust relock index over the two bounded inputs. It does not try every combination of frames. The harness decodes the files a second time on retry. No speed or memory improvement has been established. The FFmpeg adapter still needs the complete clip in its batch. Next, test whether reusing compact descriptors and requiring separate confirmation runs can reduce unnecessary retries and detect an incorrect offset without a visible gap.

## Reproduce

Follow the [pinned build instructions](README.md#run-the-comparison) and set `CLI` and `FF` to the corresponding executables. Use Python 3.10 or later, NumPy and a regular FFmpeg with FFV1 and libx264. From the repository root run

```sh
python3 -B crate-test/gap_policy.py ../test-filter "$CLI" "$FF"
```

The harness checks pair indices and distances across the CLI and Rust-backed filter, verifies step reports on relock, and tests the input orders separately. It uses the texture, blend and context options from the pinned bridge comparison. These results have a different purpose and denominator from the [single-frame restoration tests](RESTORE.md).
