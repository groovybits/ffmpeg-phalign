# Three wrong pairs with zero hash distance

Christi Kennedy · Ensomnia Labs · RC1 diagnostic · December 21, 2026

**A seven-picture motion check singled out all three one-frame slips in the Container AVC control.** The diagnostic would remove three pairs and leave that comparison empty. It recovered zero pictures. Neither released nor experimental alignment binaries have changed.

[Known edit maps and counts](result.json) · [Pair and distance traces](details.json) · [Benchmark 1.0](../../RESULTS.md)

## What distinguished the wrong time

For the 120-picture Xiph Container re-encode, both Rust profiles and both FFmpeg framealign builds returned only A69→B70, A70→B71 and A71→B72, using zero-based picture numbers. Each pair differed by **zero hash bits**. The edit map is identity. Native phalign returned no pairs.

We measured how the picture **changes** between consecutive frames. For a seven-picture neighborhood we compare six signed luma differences at full proxy resolution with a cosine similarity. We repeat the comparison holding A fixed and shifting B one picture in either direction, then holding B fixed and shifting A. The correct alternative scored higher in both directions.

| Candidate | Current | Move B earlier | Move A later |
| --- | ---: | ---: | ---: |
| A69 → B70 | 0.48104 | 0.56219 | 0.56168 |
| A70 → B71 | 0.47872 | 0.56168 | 0.55693 |
| A71 → B72 | 0.48651 | 0.55693 | 0.56532 |

Both alternatives must agree, reach 0.50, and exceed the current and opposite shifts by 0.05 on their respective sides. A current chroma similarity of at least 0.25 blocks a veto if it beats both alternatives by at least 0.05. Three adjacent accepted pairs must concur. A missing neighbor or clock intervals spanning more than one millisecond of variation prevent a vote. Absolute timestamps do not supply a match. The test inspects at most four pictures either side per vote and needs two further votes to establish a run. The file harness buffers complete short clips. A streaming implementation and its cost remain untested.

## Results on the 44 checks

Each of four inputs gets identity, AVC, heavy compression, genuine one-frame offsets both ways, a cut, a repeat, a compensated repeat and drop, a speed change, a hold spanning a cut and weak mixtures. The inputs comprise one known real sequence plus a generated moving pattern and two derivatives with localized motion or changing chroma. They share content and cannot estimate field performance. The target informed the thresholds.

The CLI and graph agreed for both orders on all 44 cases per build, including distances, frame bytes, steps, timestamps and gap hints. The Python diagnostic operated on their maps after matching. Its decisions were symmetric. Count each comparison once per profile. No replacement pair can be admitted by this test.

| Profile | Correct / eligible | Misses | Wrong time / accepted before | After review | Mixtures still accepted | Correct lost by review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Beta 2 | 3,444 / 4,897 | 1,453 | 3 / 3,520 | 0 / 3,517 | 73 | 0 |
| Regional research | 3,451 / 4,897 | 1,446 | 3 / 3,525 | 0 / 3,522 | 71 | 0 |
| Native phalign with SADD, window 8 | 2,592 / 4,897 | 2,305 | 0 / 2,652 | Unchanged | 60 | — |

Zero wrong-time pairs still permits mixed exposures. Votes in the results give the two picture indices, proposed relative shift, then current and alternative cosine values for luma followed by chroma. A vote is only a reason to withhold.

### A separate regression found by the controls

On moving.weak_echo, Beta 2 had 92 correct pairs and 26 mixtures. Regional research retained 85 correct and 24 mixtures **before this diagnostic**. The existing regional initial review withheld every index from 32 through 40. Only 34 and 38 had injected mixtures. Seven genuine pictures were lost. The new temporal test casts no veto on those inputs. The localized-motion controls gained 14 correct pairs across recipes, so a net gain alone would conceal the regression.

Next test whether requiring independent center evidence can keep those seven genuine pictures while preserving both mixture exclusions. Challenge the timing check with short realigned islands, pan reversals, field swaps, cadence changes, abrupt cuts and unseen quiet sources before considering integration. Keep the official benchmark results frozen.

## Reproduction

Use the [pinned Beta 2 and regional tools](../../README.md#compare-builds) and the assembly FFmpeg 9.0.1 with libx264. Run here. The script fetches the [Xiph Container file](https://media.xiph.org/video/derf/) through the benchmark manifest, validates its SHA-256 and checks both decoded pixel digests against the original failure. Different encoder builds can cause an explicit failure. For local copies append --cache DIR --offline to each check.py invocation. The test requires the benchmark's 16 GiB free-space floor.

```sh
set -eu
out=$(mktemp -d)
set -- --beta2 "$BETA/framealign" "$BETA/ffmpeg" --regional "$NEXT/framealign" "$NEXT/ffmpeg"
python3 test_quiet.py
python3 check.py "$@" --out "$out/result.json"
python3 summary.py "$out/result.json"
python3 check.py "$@" --trace --out "$out/details.json"
diff -u result.json "$out/result.json"
diff -u details.json "$out/details.json"
```

The five unit checks inject hypotheses directly and are separate from the measured alignment counts. The experiment uses only existing public benchmark material and generated controls.
