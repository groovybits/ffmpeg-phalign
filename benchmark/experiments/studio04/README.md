# Native picture recovery on 36 development cases

See [results for all 386 fixed comparisons](RESULTS.md), including 176 development cases and 210 evaluation cases.

FrameAlign 0.4.0-dev.1 found **600 additional exact pairs** on this selected subset of the [fixed comparisons](../beta3/release-scope.json). It retained all 1,229 earlier pairs with the same distances. Both the Rust CLI and the Rust-backed FFmpeg `framealign` filter returned zero wrong or extra pairs in both input orders.

The measurements cover short, completed files with regional recovery enabled. We used these cases during development. They do not estimate accuracy on unseen footage, live feeds, browser previews or the separate C `phalign` filter. The [released suite results](https://github.com/groovybits/videobench/blob/suite-v0.3.0/tests/suite/RC1.md) have a different scope.

| Comparison | Cases | Eligible pairs | Suite 0.3.0 | Development | Gain |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reversed field order, top first | 5 | 600 | 0 | 203 | 203 |
| Reversed field order, bottom first | 5 | 600 | 0 | 189 | 189 |
| Reversed field order, native PAL DV | 1 | 120 | 4 | 4 | 0 |
| H.264, CRF 38 | 5 | 600 | 168 | 274 | 106 |
| H.264, CRF 24 | 5 | 600 | 544 | 553 | 9 |
| Unrelated programs | 5 | 0 | 0 | 0 | 0 |
| Edit, freeze and field processing controls | 10 | 791 | 513 | 606 | 93 |
| **Total** | **36** | **3,311** | **1,229** | **1,829** | **600** |

Coverage rose from **37.12% to 55.24%**. Of the 29 cases with eligible pairs, 12 previously returned an empty map and three still do. The seven cases with no eligible pairs stayed empty. We count each case once, regardless of how many programs or input orders ran.

## What changed

* **Compressed pictures.** Motion between adjacent pictures can be hard to distinguish from encoding noise. The new check looks four or eight pictures before and after a candidate. It needs motion agreement in multiple regions and evidence that the candidate fits better than nearby and distant alternatives. It leaves ties and unsupported endpoints alone.
* **Reversed fields.** With an empty map, the matcher checks whether the central picture alternates between backward and forward motion. It requires a unique match in both directions for each side of a swap. A swap such as A0 → B1 and A1 → B0 would move one output backward. The matcher can return at most one of these pairs. It preserves the time order of both outputs.

The [scorer](../../score.py) uses the known edit list and unique source pictures. We kept the denominator unchanged. Of 1,482 missed pairs, at least 660 cannot fit alongside their partners in any strictly increasing map because the test reversed successive fields. In native PAL DV the count remained at four of 120. The new checks do not repair a recording or deinterlace the input.

## Reproduce the comparison

Run [check.py](check.py) from this directory with Python 3.11 or later and NumPy. Use the same stock FFmpeg and FFprobe on PATH for both builds. We used version 9.0.1 with the [benchmark dependencies](../../README.md#reproduce-a-case). A changed input, decoded picture digest, timestamp sequence or edit list stops the comparison.

Prepare two separate build directories, each containing the Rust executable named `framealign` and the patched FFmpeg executable named `ffmpeg`. Symlinks work. Always link the filter to the Rust checkout used for that directory.

* **BASE** uses the [suite 0.3.0 pins](https://github.com/groovybits/videobench/blob/suite-v0.3.0/suite.json), [Rust bfa78219](https://github.com/groovybits/framealign/tree/bfa78219eb820e68fef1f4b5ddecbab8479fb59f) and [adapter 719721a3](https://github.com/groovybits/ffmpeg-phalign/tree/719721a35173b426fb98b5aae87970b044f40fe0).
* **TRIAL** uses the same adapter linked with [FrameAlign development source](https://github.com/groovybits/framealign/tree/ed080f19266f662d435308717f7135e940e54dae). The two changed Rust files for this measurement have the following SHA-256 digests. Verify the source before building because development continues on main.

```text
a27fefaebd58f77c0a12306f4f190d635869f7d674d4c26e0de2a7d7cf16b837  regional/normalize/innovation.rs
a79e1e5d297359d0e7046b4e590486a33559bfea17a465484d0e5eb914c396f8  regional/field_order.rs
```

For each build, start in a fresh parent directory with sibling checkouts named `framealign` and `ffmpeg-phalign`. Use Cargo, Rust, a C toolchain, NASM, Make, curl, patch and tar with xz support. The [bridge build](../../../build-bridge.sh) verifies the FFmpeg source archive. Use the resulting `bin` directory as BASE or TRIAL.

```sh
set -eu
cargo build --release --frozen --manifest-path framealign/Cargo.toml
sh ffmpeg-phalign/build-bridge.sh "$PWD/framealign" --enable-zlib --enable-filter=setparams
mkdir bin
cp framealign/target/release/framealign bin/framealign
cp ffmpeg-phalign/build.*/ffmpeg-9.0.1/ffmpeg bin/ffmpeg
```

The runner reads a local cache without downloading media. Set CACHE to the directory holding permitted copies with the names and hashes in [sources.json](../../sources.json). The quick check needs `bus_cif.y4m` and `mobile_cif.y4m`. The default 22 core cases also use `akiyo_cif.y4m` and `small_test2.dv`. Use a fresh output directory for every run. The default free-space floor is 16 GiB plus 256 MiB for a case.

```sh
out=$(mktemp -d)
python3 -IB check.py --baseline "$BASE" --trial "$TRIAL" --cache "$CACHE" \
  --case mobile.crushed --case bus.tff_wrong --out "$out/quick"

python3 -IB check.py --baseline "$BASE" --trial "$TRIAL" --cache "$CACHE" \
  --out "$out/core"
```

| Run | Cases | Before | After | Eligible |
| --- | ---: | ---: | ---: | ---: |
| Quick | 2 | 63 | 166 | 240 |
| Core, including the quick cases | 22 | 796 | 1,146 | 2,099 |
| Core and optional research track | 36 | 1,229 | 1,829 | 3,311 |

Only with a [permitted local Crowd cache](../../RUNS.md#local-execution), include the 14 additional research cases.

```sh
python3 -IB check.py --baseline "$BASE" --trial "$TRIAL" --cache "$CACHE" \
  --with-crowd --out "$out/all"
```

[The regional profile](../../compare.py) runs `--file-recovery --regional-recovery` in the CLI and `file_recovery=1:regional_recovery=1` in the FFmpeg filter with the same additional controls as the original benchmark. [The replay](../beta3/replay.py) checks the CLI report against the filter trace and every decoded picture on both output pads. The comparison rejects reused or crossing coordinates, unexpected pairs, lost pairs, changed distances on retained pairs and inconsistent clocks, steps or output hashes after swapping inputs. The final line summarizes the selected cases. Keep generated records and source media local.


## Frame rate conversion

A separate [Rust change](https://github.com/groovybits/framealign/tree/2a979f89b89e02daa6ffe1886ef60471b4119388) checks regular 30 and 25 fps clocks on short files. Every five output pictures span six input periods. The code learns the offset only when reciprocal visual matches support the same schedule. A new pair also needs motion agreement with two neighbors. Irregular clocks, ambiguous offsets and conflicting previous matches disable this path.

The five conversion cases are separate from the 36 above. We recovered 220 additional pairs, from 232/500 (46.4%) to 452/500 (90.4%). All 232 earlier pairs stayed in place. No wrong or duplicate pairs appeared in either direction. The remaining 48 were left unresolved. This check does not apply to equal-rate files or lengths over 256 pictures.

Build TRIAL from the linked change. Use the same procedure and permitted local cache as above.

```sh
python3 -IB check.py --baseline "$BASE" --trial "$TRIAL" --cache "$CACHE" \
  --rate --with-crowd --out "$out/rate"
```

Without `--with-crowd`, only the three core cases run (164/300 to 273/300).

## Variable timestamps

Some files keep the original timestamps when pictures are skipped. On short recordings, [the Rust matcher](https://github.com/groovybits/framealign/tree/dafd1d954afe02e0ea36bc1f96efbc04d309e056) now checks whether the shorter file advances by one or two periods of the longer file. Both the step sizes and the full timeline must agree within 1.5 ms. At least 60% of the shorter file must support one offset through reciprocal picture matches, including neighbors across each kind of step. Each new pair needs its own visual evidence and corroborating motion in at least two regions. The code leaves skipped ticks empty. A conflicting existing pair rules out the proposed offset.

On five separate variable-timestamp development cases, correct pairs rose from **220/450 (48.89%) to 424/450 (94.22%)**. This recovered 204 of 230 previous misses. There were no new wrong pairs, lost matches or changes to retained distances. Twenty-six pairs remain unresolved. Both input orders, the CLI and both output pads of the Rust-backed FFmpeg filter passed the checks. The filter now includes already accepted interior pairs when evaluating timing, just as the CLI does.

Build TRIAL from the linked Rust revision using the same adapter as above. The three core cases alone rose from 125/270 to 247/270. Omit `--with-crowd` to run just those.

```sh
python3 -IB check.py --baseline "$BASE" --trial "$TRIAL" --cache "$CACHE" \
  --variable --with-crowd --out "$out/variable"
```

### Review the fixed comparisons

Use the same local sources, encoder build and Python environment for the two runs. The complete check requires the permitted research cache. Each run has a separate output directory. Resume an interrupted run with the same arguments. The check enforces the existing 386-comparison list and verifies the decoded inputs against its hashes.

```sh
python3 -IB ../beta3/release_replay.py --cache "$CACHE" --build "$BASE" --out "$out/baseline"
python3 -IB ../beta3/release_replay.py --cache "$CACHE" --build "$TRIAL" --out "$out/candidate"
python3 -IB review_release.py --baseline "$out/baseline" --trial "$out/candidate" > "$out/review.json"
```

The review counts targets once. It reports cases with no eligible targets separately, requires an unchanged distance for each existing pair and checks both directions. CPU microseconds include both input orders. A missed target that fits between existing pairs is only a possibility. There may be too little picture evidence to identify it. The JSON excludes failed cases from the verified totals and the command fails on regressions. Keep raw results local.
