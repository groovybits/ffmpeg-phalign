# phash and phalign for FFmpeg

**[Perception Studio](https://github.com/groovybits/videobench/tree/main) · Light, sound, context.**

[Ensomnia Labs](https://ensomnia.net/lab/) · The lab that never sleeps.

PHAlign pairs corresponding pictures in an FFmpeg filter graph. The Perception Studio build offers two matchers. `phalign` uses C and `framealign` calls the shared Rust matcher. Send the paired outputs to SSIM or, for a completed recording, libvmaf.

By Christi Kennedy · Native filter and Rust integration

**[Alignment Benchmark 1.0](benchmark/README.md)** · [Initial results](benchmark/RESULTS.md) · [Per-case results](benchmark/evidence/cases.csv)

[Full changelog](CHANGELOG.md) · [Reproduce the tests](CHANGELOG.md#reproduce-the-tests) · [All commits](https://github.com/groovybits/ffmpeg-phalign/commits/main/)

**0.6.0 · Native frame matching** · With both tools on 0.6.0, use `framealign=cli_defaults=1` in FFmpeg for standalone tracking. Feed both paths the same 8-bit working pictures. For changing lower graphics try regional recovery separately. Leave ambiguous pictures unscored.

**0.4.0 · Previous native benchmark** · Across [386 fixed comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/1cf06802838c06a83dd5d06029620431906cd1d7/benchmark/experiments/studio04/RESULTS.md), the CLI and the Rust-backed FFmpeg filter recovered 22,840 of 33,719 eligible pairs (67.74%), up from 20,412 (60.54%). They kept every previously correct pair with no wrong or duplicate pairs observed in either input order. On the 210 evaluation cases alone, coverage rose from 58.16% to 63.77%. These results cover optional regional recovery on short files. Browser previews, live inputs and the C `phalign` filter have separate behavior.

**[Perception Studio releases](https://github.com/groovybits/videobench/releases)** · [Native build and commands](https://github.com/groovybits/videobench/blob/main/RELEASE.md#recover-pairs-in-completed-files) · [Reproduce the frame matching checks](https://github.com/groovybits/ffmpeg-phalign/tree/1cf06802838c06a83dd5d06029620431906cd1d7/benchmark/experiments/studio04)

[Earlier baseline](https://github.com/groovybits/ffmpeg-phalign/blob/19363470a2092dee390c783d71be6defa2ca12b8/benchmark/experiments/beta6/RESULTS.md) · [Broadcast format checks](https://github.com/groovybits/videobench/blob/main/tests/broadcast/BROADCAST.md) · [Audio on and off](https://github.com/groovybits/ffmpeg-phalign/blob/19363470a2092dee390c783d71be6defa2ca12b8/benchmark/experiments/audio-assist/RECOVERY.md) · [Release roadmap](https://ensomnia.net/lab/roadmap/)

Pair `framealign 0.6.0` with `ffmpeg-phalign 0.6.0` and build the filter against that same core. For another suite version, follow its [manifest](https://github.com/groovybits/videobench/blob/main/suite.json) to reproduce the exact native tools. The matching defaults are unchanged.

In [VideoBench](https://ensomnia.net/lab/videobench/), open [TapeDeck](https://github.com/groovybits/tapedeck/tree/suite-v0.6.0) or choose a reference and an encode from your files. Select **Compare clips**, drag the wipe across an edge and step through nearby pairs. Turn on **Show gaps** to inspect unmatched pictures.

For a separate measurement on supported recordings, choose **VMAF → Run VMAF**. Check how many pictures contributed to the score, then select **Worst pair**. The browser preview and VMAF use different capture paths. Their pair counts can differ.

[Run an encoding experiment](https://github.com/groovybits/videobench/blob/main/EXPERIMENTS.md) on Mac or from the command line. Choose a clip or a full master, compare H.264 or HEVC settings and repeat a saved run. Each encode can have its own size, frame rate and AAC bitrate.

**Build from source** · Use [build-bridge.sh](build-bridge.sh) with the [FrameAlign source](https://github.com/groovybits/framealign). The filter links the matcher at build time. Rebuild the executable to pick up a new version.

**Which filter calls Rust?** The patched executable is named `ffmpeg-phalign`. Choose `framealign` in the graph to run the shared Rust matcher. The [build script](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/build-bridge.sh#L26) links a static library. The [C adapter](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/vf_framealign.c#L460) passes picture evidence to the [Rust bridge](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/bridge.rs#L295) and returns paired video outputs. The `phalign` filter uses its own C matcher. The Cargo library helps construct graphs and read reports. Install the patched executable separately.

Check `ffmpeg-phalign -hide_banner -h filter=framealign` before running a graph. The Rust filter expects 8-bit 4:2:0. Use `-noauto_conversion_filters` to catch implicit depth changes. See [picture preparation and format checks](https://github.com/groovybits/videobench/blob/main/PICTURE-QUALITY.md).

[Pair reports](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/README.md#export-a-limited-set-of-pairs) cover output limits, unmatched spans, clocks and field changes. [FFmpeg output tests](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/verify_drain.py) show how to trim one output without truncating the other.

Use `file_recovery=1:regional_recovery=1` with the Rust-backed `framealign` filter for picture comparisons and `avalign` for sound support. Native `phalign` retains its existing search. Leave file recovery off on live inputs. The regional path works in 8-bit 4:2:0. Keep original pictures for high-depth quality comparisons.

**AudioAlign and AVAlign source** · [Rust audio matcher](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/audio.rs) · [Fingerprints](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/fingerprints.rs) · [CLI](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/audio_cli.rs) · [FFmpeg AudioAlign](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/af_audioalign.c) · [FFmpeg AVAlign](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/vf_framealign.c#L770-L781) · [Build and run](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/AUDIO.md) · [Tests](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/test_audioalign.py)

For the current source, use the [suite manifest](https://github.com/groovybits/videobench/blob/suite-v0.6.0/suite.json). [Development roadmap](https://github.com/groovybits/videobench/blob/main/ROADMAP.md)

`phash` adds a 64-bit perceptual hash to each picture. `phalign` takes a reference and a candidate video, looks for corresponding pictures and emits each accepted pair on the same timestamp. You can send the outputs to PSNR, SSIM, libvmaf or a side-by-side preview. Both filters run without OpenCV.

This is an experimental patch for FFmpeg 9.0.1. A matching hash alone cannot establish that two pictures are the same. A gap can mean a missing frame, an edit or insufficient evidence.

[Native baseline source](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.2) · [FrameAlign research log](https://github.com/groovybits/framealign/blob/main/RESEARCH.md)

[ffmpeg-phalign 0.6.0](https://github.com/groovybits/ffmpeg-phalign/blob/main/CRATE.md) provides Rust helpers for video and audio filters and includes their source and patches. Cargo leaves FFmpeg unchanged. [Check the packages against a known edit](crate-test/).

## Compare by position

**In development.** Use this control when you already know that one decoded picture went into each output picture in the same order. Check that `ffmpeg-phalign -hide_banner -h filter=framealign` lists `alignment`. The default is `on`.

```sh
ffmpeg-phalign -hide_banner -i reference.mkv -i encode.mkv \
  -filter_complex '[0:v:0][1:v:0]framealign=alignment=off:gap_spans=1[ref][enc];[enc][ref]psnr[quality]' \
  -map '[quality]' -f null -
```

Position 0 goes with position 0, then 1 with 1, until one input ends. Both outputs use the reference clock. Original timestamps stay on both frames. Use matching geometry and picture formats for PSNR. A dropped picture, insertion or rate conversion can shift every later comparison. Switch back to recognition to investigate.

The filter skips the Rust matcher and keeps one pending picture per input. At EOF it reports the longer input’s remaining pictures as a tail. `gap_spans=1` adds half-open tail ranges. `max_pairs` limits the number sent downstream and reports those omissions separately. Let both inputs finish to obtain the totals. A consumer stopping early can prevent a final count.

Both outputs carry `lavfi.phalign.source=index`, `lavfi.phalign.alignment=off` and `lavfi.phalign.measured=0`. There is no hash distance. A PSNR or VMAF score describes the supplied positions and cannot confirm a match. Rust callers can use `ffmpeg_phalign::INDEX_PROFILE`. The `parse_pair` helper ignores position records. This mode applies only to `framealign`. Combining it with recognition or analysis options stops the graph with an error.

Run `python3 test_alignment_off.py /path/to/ffmpeg` to check order, timestamps, unequal lengths, output limits and metadata.

## Standalone tracking profile

**Standalone tracking** · Build both projects from the same 0.6.0 release with `sh build-bridge.sh /path/to/framealign`. The [FrameAlign core](https://github.com/groovybits/framealign) and adapter must both support the profile. Check for `cli_defaults` with `ffmpeg-phalign -hide_banner -h filter=framealign`. The build script prints the path to the executable. Use that path in place of `ffmpeg-phalign` if you have yet to install it.

To reproduce the default tracking settings of `framealign reference.mkv encode.mkv` inside FFmpeg, run

```sh
ffmpeg-phalign -hide_banner -i reference.mkv -i encode.mkv \
  -filter_complex '[0:v:0][1:v:0]framealign=cli_defaults=1[a][b]' \
  -map '[a]' -map '[b]' -f null -
```

This profile uses the CLI’s median63 hash and grayscale refinement. Plain `framealign` in FFmpeg keeps its mean64 profile with additional color and temporal checks. Choose one profile per comparison. The standalone option rejects recovery, scene and gap-trace options. Rust applications can use `ffmpeg_phalign::CLI_PROFILE` in their own graphs.

Compare identical decoded inputs. Select the same programs and tracks, and apply any deinterlacing before matching. The filter buffers both inputs until EOF and accepts limited-range 8-bit 4:2:0 with up to 2,048 pictures per input and 268,435,456 combined pixels. Format conversion can change the pictures. A gap means the matcher did not verify a partner. Check the source before attributing a gap to a lost picture.

For high-depth sources, FFmpeg may insert a format conversion before the filter while the standalone CLI builds thumbnails directly from the higher precision source. Use `-noauto_conversion_filters` to catch a hidden conversion. For matching only, create each working copy once and feed those same copies to both tools. For example, for a progressive, limited-range input use

```sh
ffmpeg -n -i source.mov -map 0:v:0 -an -vf format=yuv420p -c:v ffv1 -fps_mode passthrough working.mkv
```

Keep the original depth and transfer characteristics for quality assessment. A working copy made this way still has its original transfer function. This step does not tone-map HDR to SDR.

## Delivery and matched quality in Perception Studio 0.6.0

The Rust-backed filter reports the planned pair count and when it dispatches a pair. A later filter can trim either output. Count the pictures at the end of the graph to see what reached the file. [Check output delivery](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/verify_delivery.py).

For standalone `framealign --vmaf`, use two tagged, progressive 1080p BT.709 SDR MP4s with 1–64 frames each. Follow the [paired FFmpeg build and CLI instructions](https://github.com/groovybits/videobench/blob/main/NATIVE-VMAF.md). Open the result in [VideoBench](https://ensomnia.net/lab/videobench/) to inspect gaps and individual scores.

The [native `phalign` filter](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/vf_phalign.c#L583-L601) and the [Rust-backed `framealign` filter](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/vf_framealign.c#L506-L539) attach `lavfi.phalign.*` metadata to both pictures of each emitted pair. Use `reference` and `candidate` for source indices. With `framealign=scenes=1`, the metadata also identifies scenes and recurring shots. For skipped pictures, inspect the input stream or the gap report.

## Cargo and the VMAF demo

The [audio-enabled release](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/AUDIO.md) pairs the standalone CLI with the custom FFmpeg build. Picture alignment still works without audio. Use `framealign --audio-align` for sound, `--audio-fingerprints` for acoustic landmarks or `--av-align` to measure how the sync changed between two copies. Audio inputs are limited to 12 seconds per side. The [tests](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/test_audioalign.py) check both input orders and the aligned samples.

The [0.1.0-alpha.3 FFmpeg source preview](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.3) contains both filters and a runnable comparison. [ffmpeg-phalign 0.6.0](https://crates.io/crates/ffmpeg-phalign/0.6.0) is the separate Rust library for composing filter graphs and parsing matches. The graph needs a patched FFmpeg with libvmaf.

```sh
cargo install framealign --version '=0.6.0' --locked --root ./demo-tools
```

```toml
[dependencies]
framealign = "=0.6.0"
ffmpeg-phalign = "=0.6.0"
```

[framealign 0.6.0](https://crates.io/crates/framealign/0.6.0) provides the matching library and CLI. Cargo leaves your system FFmpeg unchanged. [Watch the demo and download both videos](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.3) or [run the comparison](https://github.com/groovybits/ffmpeg-phalign/blob/d27498a12d40538e8653872e1af95dcb637e0ba8/VMAF-DEMO.md). The same 136 surviving delivery frames scored 44.80 by timestamp and 98.12 after matching. Eight source pictures were still missing.

## In-process Rust experiment

The following links document earlier experiments. For the released implementation, use the [pinned adapter sources](https://github.com/groovybits/ffmpeg-phalign/tree/719721a35173b426fb98b5aae87970b044f40fe0).

The [research branch](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/BRIDGE.md) adds a two-output `framealign` filter that uses the [bridge.12 Rust matcher](https://github.com/groovybits/framealign/tree/7d5d48b832463943b547c349255408aec2ddcd09). An [early gap test](https://github.com/groovybits/ffmpeg-phalign/blob/9c47a7cf8af4c06c9484a9a818614590d0d3aa20/BRIDGE.md) recovered the full sequence after a 1,200-frame insertion. In [192 generated comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/a9029d655d65533cffab89d6cea2bc9bf91afb12/SEQUENCE.md), the tested CLI and filter agreed on their frame maps, including the remaining mistakes.

[Color timing study and test commands](https://github.com/groovybits/ffmpeg-phalign/blob/88b55af576725161e899a1862fdd13e76a4a2f57/CHROMA-GUARD.md) · The optional guard withheld 831 wrong pairs while keeping all 3,707 correct pairs on 198 generated stress comparisons.

[Replay test and results](https://github.com/groovybits/ffmpeg-phalign/blob/73609130235376b47df770274174287d3da5871e/REPLAYS.md) · The optional replay check withholds ambiguous occurrences before quality scoring.

The Rust filter waits for both inputs to end. Use the released build above for both filters. The commands below build native PHAlign.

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
python3 test_exact_gap.py ./ffmpeg-phalign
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

Explore the [interactive frame map](https://ensomnia.net/lab/#framealign) or build [FrameAlign](https://github.com/groovybits/framealign) locally. [TapeDeck](https://ensomnia.net/hls-video-gallery/) shows the frame maps for the public test encodes.

## Limits

The native matcher recovered 273 of 2,172 expected pairs across twelve edited, downscaled H.264 comparisons on six short local excerpts. SADD did not increase recovery on those excerpts. Their six even-versus-odd controls yielded no pairs. The test set guided tuning. Static holds, heavy compression, repeated material and long trims can produce very low coverage. A short window can also accept a wrong picture. Check the map before interpreting a score. Skipping difficult pictures can bias averages upward, and joining unrelated intervals can affect temporal features in VMAF.

## Development

I used AI to implement the filters, write the comparison scripts and run tests.

## License

Copyright (c) 2026 Christi Kennedy. [LGPL-2.1-or-later](LICENSE). See [NOTICE](NOTICE).
