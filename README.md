# phash and phalign for FFmpeg

By Christi Kennedy · Beta 10 · FFmpeg PHAlign 0.2.0-beta.10

The Beta 10 [GroovyVideoBench experiments](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.10/EXPERIMENTS.md) runner offers saved runs, clip windows and H.264 or HEVC settings on Mac and the command line. The filters and matcher are unchanged from Beta 9. The Rust-backed `framealign` filter reports the planned pairs and the pairs it dispatches separately. Check the [native VMAF profile](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.10/NATIVE-VMAF.md) for scoring limits.

## Trim each aligned output independently

A downstream trim on one video branch now allows the other branch to finish. For a 60-pair input, trimming one side to seven frames yields 7 and 60 in either order. To limit both outputs together, set `max_pairs` on the filter. The matcher still reads the full bounded input.

Build with `sh build-bridge.sh ../framealign --enable-demuxer=yuv4mpegpipe --enable-filter=setfield,testsrc2 --enable-muxer=framecrc`. Put the resulting ffmpeg and matched framealign CLI in the same directory. Run `python3 -B verify_drain.py /path/to/pair` to check independent consumers, empty inputs and frame limits. This check does not measure cancellation or peak memory.


[Conditional file recovery](BRIDGE.md#conditional-file-recovery)

[Align before VMAF](VMAF-DEMO.md) · [Full changelog](https://github.com/groovybits/ffmpeg-phalign/blob/main/CHANGELOG.md) · [Rust helper 0.2.0-beta.10](https://crates.io/crates/ffmpeg-phalign/0.2.0-beta.10) · [FrameAlign CLI and library](https://crates.io/crates/framealign/0.3.0-beta.10)

`phash` adds a 64-bit perceptual hash to each picture. `phalign` takes a reference and a candidate video, looks for corresponding pictures and emits each accepted pair on the same timestamp. You can send the outputs to PSNR, SSIM, libvmaf or a side-by-side preview. Both filters run without OpenCV.

This is an experimental patch for FFmpeg 9.0.1. A matching hash alone cannot establish that two pictures are the same. A gap can mean a missing frame, an edit or insufficient evidence.

## Video pair output controls

Beta 8 adds `max_pairs` and `gap_spans` to the Rust-backed
`framealign` and `avalign` filters. For example, send the first 37 aligned pairs
to PSNR and log the unmatched ranges for the whole input.

```sh
ffmpeg -i reference.mp4 -i encode.mp4 -filter_complex \
  '[0:v][1:v]framealign=max_pairs=37:gap_spans=1[ref][enc];[enc][ref]psnr[out]' \
  -map '[out]' -f null -
```

The default limit is 0 (all). The output limit is applied **after** matching and
map validation. It does not reduce input, pixel or buffering requirements.
With a positive limit, `pair_output` reports how many pairs were available,
planned and omitted by the limit. The `matched` summary has `scope=plan`.
A `pair=` line with `stage=dispatch` records an attempt to send the pair.
A trim, error or cancellation can leave fewer frames at either destination.
For completed exports, check the process status and count frames at each
destination. Discard cancelled jobs even when a partial file looks valid.

Beta 8 logs used `emitted` for the planned count. Readers of historical logs
should accept either spelling. The separate Rust CLI continues to use
`emitted` for entries written to its JSON report. The `avalign` audio
outputs and A/V clock estimate still cover the original interval.

Run `python3 -B verify_cancel.py build/check` on POSIX to compare each
output against a clean run with both input orders. The test interrupts
its own FFmpeg children during input and output and checks the frame
hashes and timestamps that reached each destination.

Run `python3 -B verify_delivery.py build/check` to check the comparison
report in both input orders. A clean run must publish a complete map.
The test also interrupts the child process, simulates a late failure
and supplies incomplete or duplicate PSNR and SSIM rows. No failed
case may publish a final map. Intermediate files are diagnostic only.
The final file is synced and linked into place without overwriting another
result. Choose an output directory on a filesystem that supports hard links.
A forced kill can leave a hidden temporary file. Use the exit status and
completed map together.

With `gap_spans=1`, the log includes half-open reference and candidate frame
ranges for lead, interior, tail or wholly unresolved sections. In
`left=[21,26) right=[21,21)`, five reference pictures have no counterpart.
The observation alone does not establish the cause of an edit. Export limits
do not create or hide gaps. Neither option changes the native `phalign` filter.

Build the [paired Rust branch](https://github.com/groovybits/framealign/tree/research/beta8-output)
alongside this branch. From this directory, with Rust sources in `../framealign`,
run the following on a clean checkout.

```sh
cargo build --manifest-path ../framealign/Cargo.toml --locked --release --bin framealign
sh build-bridge.sh ../framealign --enable-demuxer=yuv4mpegpipe
mkdir -p build/check
cp "${CARGO_TARGET_DIR:-../framealign/target}/release/framealign" build/check/
cp build.*/ffmpeg-9.0.1/ffmpeg build/check/
python3 verify_pair_output.py build/check
python3 verify_timeline.py build/check
```

Pass a second directory with the released Beta 7 pair to also compare the
default CLI reports, pair logs and frame hashes. Fixtures are generated
inside a temporary directory. The check covers both input orders and video
pads, original timestamps, pixel hashes, EOF, audio retention and invalid
limits. This tests output behavior separately from matching accuracy.

## Read the clocks and field order

Set `cadence_report=1` on `framealign` or `avalign` to log one JSON record per line at info level.
The report reads the full map even when you limit the output. Picture indices
start at zero. A field-order range [a,b) covers pictures a through b−1 and
describes decoder flags. An interval range [a,b) spans b−a steps from the
timestamp at a to the timestamp at b. A compatible rate needs at least three
positive steps and a unique fit among eight common rates. A null rate leaves
the interpretation open. Missing timing stays unknown.

A `pair_step` lists the two accepted endpoints on each side when at least one
deck advances by more than one picture. This alone cannot tell you whether
the encoder inserted a picture or the matcher skipped one. See the timeline
for separate evidence of repeated previews.

Run `python3 verify_clock_runs.py build/check` with the paired build directory, FFprobe and a full FFmpeg on PATH. It generates fixed-rate, variable-rate, field-order and 24 to 30 fps controls and compares both outputs with reporting on and off.

## Read the timeline

Add `timeline_events=1` to the paired build of `framealign` or
`avalign` to receive one `timeline_event=` JSON record per observation at
info log level. Old libraries without the optional Rust interface omit this
switch. Run the commands above to reproduce the checks.

```sh
ffmpeg -i reference.mp4 -i encode.mp4 -filter_complex \
  '[0:v][1:v]framealign=relock=1:timeline_events=1:gap_spans=1:max_pairs=7[a][b];[b][a]psnr[out]' \
  -map '[out]' -f null -
```

The report covers the entire analyzed input before limiting the export.
It uses zero-based picture indices and half-open ranges. Observations can
overlap. They never add or remove pairs.

* `same_thumbnail` means identical consecutive 8×8 samples on all three planes.
  Fine detail can differ. `quiet_run` uses the existing low-change detector
  over at least six pictures. Neither observation proves a frozen feed.
* `both_unmatched` means both sides lack partners between two accepted
  anchors. A substitution is possible. The report leaves the cause open.
* `same_pts` and `backward_pts` identify repeated or decreasing presentation
  times. `long_step` spans more than twice the upper median of at least three
  positive intervals. A variable frame rate can produce this signal.
  `at` indexes the second picture. The two observed times are in microseconds.
  An incomplete time series produces `clock_unavailable` for the affected side.

In a generated test, pictures 22 through 29 were replaced with a flat patch.
Both input orders reported the interval `[22,30)` on both sides and a quiet
run on the altered side, even when only seven pairs were exported. A separate
timestamp change at picture 20 was still visible with the same limit. These
checks cover report behavior on short inputs. They do not measure accuracy.

## Rust-backed filter experiment

[Review unscored timing hints](GAP-TRACE.md) · [Build the paired bridge.11 source](BRIDGE.md#reproduce-the-build) · [Recount the generated tests](verify_gap_trace.py)

[Screen color timing conflicts](CHROMA-GUARD.md) · Bridge.10 adds the optional `guard_chroma=1` check before emitting matched pictures. It uses the same regional motion evidence as the CLI’s `--guard-chroma`.

[Shot and repeat study](SCENES.md) · Enable `scenes=1` with bridge.8 to mark recurring shots and inspect possible extra segments. This preserves the frame map.

[Sequence recovery across four codecs](SEQUENCE.md) measures long interruptions, ambiguous copies and adjacent matches with the shared Rust engine.

[Short holds and skips](EXCURSION.md) tests whether a repeated picture and a nearby deletion can fool both input orders.

[Small moving regions and BT.709 conversion](SPARSE.md) covers the previous shared matcher and paired filter.

[Weak blends and compression](EXPOSURE.md) covers the earlier exposure check, two sets of new scenes and the first untouched picture after a blend.

[Review accuracy across 142 generated comparisons](ACCURACY.md). The detail and blend checks remain optional.

[Build and test the two-output framealign filter](BRIDGE.md) on this branch. It uses the same Rust matching code as the standalone program. The native PHAlign build below remains available separately.

## Build

The script verifies the FFmpeg source archive, adds the filters and builds a local `ffmpeg-phalign`. It leaves the system installation alone. Use a C compiler, Make, curl, patch and tar with XZ support. For VMAF, install libvmaf and pkg-config before configuring.

```sh
sh build.sh --enable-libvmaf
./ffmpeg-phalign -version | head -1
./ffmpeg-phalign -hide_banner -h filter=phalign
```

Omit `--enable-libvmaf` for a build without VMAF. On Apple silicon, `sh mac-build.sh` selects the smaller tested build with libvmaf, H.264, HEVC, VP9 and FFV1 decoding. For an offline build set `FFMPEG_ARCHIVE` to the path of the FFmpeg 9.0.1 tar.xz file. Use `sh build.sh --prepare-only` to prepare the source tree.

## Reproduce a dropped picture and a black insert

The test requires Python 3.10 or later and a separate ffmpeg on PATH with testsrc2 and libx264. Give the test a new directory.

```sh
python3 demo.py ./ffmpeg-phalign demo --vmaf
```

On the 120-frame test both files had the same length. The filter returned 119 pairs. The reference had no partner for frame 27. Candidate frame 77 was black and had no partner. The report uses zero-based indices.

| Reference | Candidate | Candidate minus reference |
| --- | --- | ---: |
| 0 through 26 | 0 through 26 | 0 |
| 28 through 77 | 27 through 76 | -1 |
| 78 through 119 | 78 through 119 | 0 |

Open `demo/results/map.json` for sections, gaps, original frame numbers, hash distances and scores. `side-by-side.mkv` places the accepted reference on the left and the candidate on the right. Omit `--vmaf` when libvmaf is unavailable.

## Read the hash

```sh
./ffmpeg-phalign -v error -i demo/reference.mkv \
  -vf 'phash,metadata=print:key=lavfi.phash.hash:file=-' -an -f null -
```

Each value is 16 hexadecimal digits. The filter reduces luma to 32 by 32, computes the lowest 8 by 8 DCT coefficients, clears DC and compares each coefficient with the mean. The number of differing bits ranges from 0 to 64. This distance is separate from the quality scores.

## Feed a metric directly

```sh
./ffmpeg-phalign -i demo/reference.mkv -i demo/edited.mp4 \
  -filter_complex '[0:v][1:v]phalign=window=8:distance=10[r][c];[c][r]psnr=stats_file=psnr.txt' \
  -an -f null -
```

Replace the last filter with `ssim=stats_file=ssim.txt` or `libvmaf=log_fmt=json:log_path=vmaf.json`. The metric takes the candidate first. Normalize resolution, pixel format and color interpretation before scoring. The helper expects two same-size SDR inputs.

```sh
python3 compare.py ./ffmpeg-phalign source.mov encoded.mp4 review --preview --vmaf
```

The native filter retains the current picture, `window` future positions and two confirmation pictures per input. The window defaults to 8 and ranges from 1 to 32. Larger values use more decoded frame memory. It ranks pooled luma thumbnails, checks both directions and applies the hash limit. A new inexact alignment needs three consecutive matching pictures. The two queues advance together if no pair qualifies. A long offset can remain unresolved.

The default log lists each accepted pair and each skipped picture examined. Set `log=0` to silence the per-picture log when using the filter directly. Both outputs carry `lavfi.phalign.` metadata with suffixes `pair`, `reference`, `candidate`, `distance`, `reference_pts` and `candidate_pts`. Original PTS values use each input link's own time base. Output PTS counts pairs at the reference rate, falling back to 25 fps. Playback timing and audio synchronization are outside this analysis timeline. Processing ends at the shorter input after accounting for buffered frames. An unread tail is outside the map.

## Inspect changes in luma and chroma

The optional native `sadd=1` setting measures differences on an 8 by 8 grid for each of Y, Cb and Cr. The matching default is unchanged. To use it with the edited demo, run

```sh
python3 compare.py ./ffmpeg-phalign demo/reference.mkv demo/edited.mp4 color-review --sadd
./ffmpeg-phalign -i demo/reference.mkv -i demo/edited.mp4 \
  -filter_complex '[0:v][1:v]phalign=sadd=1[r][c];[c][r]psnr=stats_file=color-psnr.txt' \
  -an -f null -
```

When multiple pictures have similar luma, a distinct chroma match can break the tie. The combined mean absolute Cb and Cr difference must be at most two code values, with a margin of at least two over the next choice. The mean absolute Y difference must also be at most two. The filter still checks luma detail, hash distance, agreement in both directions and a run of three pictures to establish a new alignment. Repeated identical pictures remain ambiguous.

On a smooth color ramp, a fixed color shift can look like a one-frame trim. When both queues begin at the same index and there is no established run, the filter checks the buffered pictures at equal indices. If each chroma plane's signed changes span at most one code value across all cells and pictures, color alone cannot establish a new offset. This can leave a true trim unresolved. Compression or nonuniform changes can still cause false matches.

In `color-review/map.json`, each accepted pair has these fields.

| Field | Meaning |
| --- | --- |
| `sadd_match` | 1 when chroma broke a luma tie in either direction, 0 otherwise |
| `mean_abs_y_cb_cr` | Mean absolute difference for each channel |
| `shift_y_cb_cr` | Mean signed difference, candidate minus reference |

Both output frames carry the same `sadd_match`, `abs_y`, `abs_cb`, `abs_cr`, `sum_y`, `sum_cb` and `sum_cr` fields under the `lavfi.phalign.` prefix. Divide the six integer sums by 64 for the means. The native report also gives each input's `observed` frame count and channel means, including skipped frames. These means can reveal a shift during a hold even when no pair qualifies. Different edits or durations can also change them. A report with no accepted pairs returns exit code 2.

Measurements use the top eight bits of YUV samples, neutral chroma for grayscale and full-range BT.601 for packed RGB. Normalize the inputs before comparing material with different color ranges or matrices. The filter leaves the original samples unchanged.

```sh
python3 test_sadd.py ./ffmpeg-phalign
python3 test_formats.py ./ffmpeg-phalign
```

The synthetic test recovers 23 pairs in both directions after dropping picture 10 from a 24-picture sequence with fixed luma and changing chroma. It rejects a false offset on a ramp shifted by +5 Cb and -3 Cr, the interleaved control and both static holds. One hold has measured shifts of +6, +8 and -4. The format test checks channel order and signs on 20 pixel formats.

## Use a Rust frame map

For seekable files the helper can run [FrameAlign](https://github.com/groovybits/framealign) with `--temporal` and apply its pairs through standard FFmpeg filters. The second pass uses a shared 24 fps analysis clock and accepts up to 512 contiguous runs per side.

```sh
python3 compare.py "$(command -v ffmpeg)" source.mov encoded.mp4 review-rust \
  --framealign "$(command -v framealign)" --preview --vmaf
```

With FrameAlign 0.3.0-alpha.3, add `--sadd` to the two-pass command to include mean absolute changes and signed shifts in Y, Cb and Cr beside each metric result. The Rust decoder uses the full FFmpeg on PATH. The native filter works independently and can use a different color conversion.

With no hash option, the helper leaves FrameAlign’s default in place. To select a method explicitly, use `--phash median63` or `--phash mean64`. The mean method uses the same DCT and bit layout as FFmpeg phash on identical 32 by 32 thumbnails. Resizing and range conversion can still change the input to the hash.

### Review possible blends before scoring

With FrameAlign 0.3.0-alpha.8 and the files from the generated demo, try the two experimental options together.

```sh
python3 compare.py ./ffmpeg-phalign demo/reference.mkv demo/edited.mp4 review-mixes \
  --framealign ../framealign/target/release/framealign --phash mean64 \
  --sadd --check-mixes --recover-overlays --vmaf
```

All three switches `--phash`, `--check-mixes` and `--recover-overlays` require `--framealign`. They leave the native filter unchanged. The helper records the selected FrameAlign settings in `map.json` and saves the original `framealign.json` beside it.

- `--check-mixes` keeps suspected blends out of the preview and metric inputs. Each entry in `possible_mixtures` contains the zero-based reference index, candidate index, hash distance and reason. The field `possible_mixture_count` counts withheld pairs. A withheld pair can also appear as two skipped pictures in `gaps`.
- `--recover-overlays` tests for a small fixed overlay and looks for additional matches using the area around it. The `overlay` field records the search result. Metrics still use the complete pictures.

The helper scores only `pairs`. When any of these three switches is active and FrameAlign accepts no pairs, the helper saves the empty map, skips scoring and exits with status 2. Review the gaps and suspected blends before interpreting the scores. Compression can hide a blend or make a genuine picture look mixed.

Run this check in a new directory with the two executables above. Omit `--vmaf` if the FFmpeg build lacks libvmaf.

```sh
python3 test_framealign.py ./ffmpeg-phalign ../framealign/target/release/framealign test-review --vmaf
```

In the generated edit test both matchers scored the same 119 pairs and skipped both gaps. PSNR, SSIM and VMAF agreed on every scored pair. In a separate lossless test the Rust pass withheld three 75/25 blends and scored the other 117 pairs in both input orders. These examples cover a single test pattern.

Explore the [interactive frame map](https://ensomnia.net/lab/#framealign) or build [FrameAlign](https://github.com/groovybits/framealign) locally. For single-stream interruption checks, see [RogueDetect](https://github.com/groovybits/ffmpeg-roguedetect). The [HLS Video Gallery](https://github.com/groovybits/hls-video-gallery) shows how playback resolution affects quality comparisons.

## Limits

The native matcher recovered 273 of 2,172 expected pairs across twelve edited, downscaled H.264 comparisons on six short local excerpts. SADD did not increase recovery on those excerpts. Their six even-versus-odd controls yielded no pairs. The test set guided tuning. Static holds, heavy compression, repeated material and long trims can produce very low coverage. A short window can also accept a wrong picture. Check the map before interpreting a score. Skipping difficult pictures can bias averages upward, and joining unrelated intervals can affect temporal features in VMAF.

## Development

I used AI to implement the filters, write the comparison scripts and run tests.

## License

Copyright (c) 2026 Christi Kennedy. [LGPL-2.1-or-later](LICENSE). See [NOTICE](NOTICE).
