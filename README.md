# FFmpeg PHAlign

[Perception Studio](https://ensomnia.net/lab/) · [Downloads](https://ensomnia.net/lab/downloads/) · [Devices](https://ensomnia.net/lab/support/#devices) · [Use cases](https://ensomnia.net/lab/features/#use-cases) · [Historical 1.1.0 manuals](https://ensomnia.net/lab/manuals/) · [Support](https://ensomnia.net/lab/support/)

FFmpeg PHAlign sends matching pictures to SSIM, PSNR, libvmaf or a side-by-side preview. When an edit shifts one recording, the filters can skip unpaired pictures and resume at the next match. The combined `ffmpeg-phalign` executable includes the Rust-backed `framealign` filter for completed recordings and the C `phalign` filter for short lookahead.

**[FFmpeg PHAlign 1.2.0](https://github.com/groovybits/ffmpeg-phalign/releases/tag/suite-v1.2.0)** works with **FrameAlign 1.2.0**. [Choose a buffer for completed clips](#choose-a-buffer-for-completed-clips). The rolling C filter also retains one extra picture per input for four-picture gap checks.

**See which pictures count.** [Open VideoBench](https://ensomnia.net/lab/videobench/) and choose **Test Tapes → Quick test card → Run reel**. The preview shows 23 matched pairs and one gap. Choose **Report → Save CSV**. The CSV has 23 data rows, one for each matched pair of samples. To score decoded frames in FFmpeg, [install or build the filters](#build).

[Choose a matcher](#choose-a-matcher) · [Optional filter prototype](upstream/README.md) · [Run the five-second demo](#reproduce-a-dropped-picture-and-a-black-insert) · [Credits & contributions](https://ensomnia.net/lab/credits/)

![VideoBench shows pair 10 of 23 on the A/B monitor, with the two sample times, waveform and vectorscope in Scopes.](docs/videobench-quick-card.png)

*The VideoBench 1.8.3 browser preview shows pair 10. The tenth data row in the CSV gives both times in microseconds (`a_time_us` and `b_time_us`).*

<details>
<summary>Run VideoBench on Windows, Android, Mac, iPhone or iPad</summary>

- **Windows** · Open the [web player](https://ensomnia.net/lab/videobench/) in Chrome or Edge. Install it from the browser menu if offered, or bookmark it.
- **Android** · Open the [web player](https://ensomnia.net/lab/videobench/) in Chrome. Choose **Add to Home screen** from the menu if available, or bookmark the page.
- **Mac** · For the full Mac app on Intel or Apple silicon with macOS 14 or later, open the [signed and notarized VideoBench 2.1.0 disk image](https://ensomnia.net/lab/downloads/#mac-download) and drag **VideoBench** to **Applications**.
- **iPhone and iPad** · Use the [web player](https://ensomnia.net/lab/videobench/). The native app requires iOS or iPadOS 18 or later.

[TestFlight 2.1.0 (74)](https://ensomnia.net/lab/downloads/#apple-store) is available to internal testers on iPhone, iPad and Mac Catalyst.

</details>

**Measure the shared program after a break.** Use the [combined build](#build) and two short, same-size, limited-range 8-bit 4:2:0 clips. Give FrameAlign the reference first. SSIM receives the encode first. This graph prints the score to the log and leaves the files unchanged.

```sh
ffmpeg-phalign -hide_banner -nostats -i program.mp4 -i airing.mp4 \
  -filter_complex '[0:v:0][1:v:0]framealign=cli_defaults=1[ref][enc];[enc][ref]ssim[quality]' \
  -map '[quality]' -f null -
```

![The framealign filter sends pairs 95 and 95, then 96 and 144 to SSIM. The 48 inserted pictures have no partner. All 240 program frames reach SSIM.](filter-graph.svg)

[Generate the two recordings](https://github.com/groovybits/videobench/blob/suite-v2.1.0/EXPERIMENTS.md#find-a-break-in-a-program) to try it. In this 24 fps example, the airing has a two-second insert. The log jumps from `reference=95 candidate=95` to `reference=96 candidate=144`. **240 pairs** reach SSIM. Check how many frames contributed to a score before comparing averages.

The `framealign` filter matches pictures by content by default. For an encode with independently verified one-to-one picture order, you can [compare by position](#compare-by-position).

For two completed recordings, try `framealign=file_recovery=1:guard_replays=1` to screen for distant replays. Short repeats can still pass. Check the gaps and original picture positions before scoring.

## Choose a matcher

| Filter | When to use it |
| --- | --- |
| `framealign=cli_defaults=1` | Reproduce the [FrameAlign CLI](https://github.com/groovybits/framealign) settings in FFmpeg on the same decoded pictures. |
| `framealign` | Use the Rust matcher with its FFmpeg defaults. For moving lower graphics on completed files, try `file_recovery=1:regional_recovery=1`. |
| `phalign` | Use the C matcher with a short lookahead. A long offset can exceed its search window. |
| `phash` | Read a 64-bit fingerprint from each frame of a single video. A shared hash alone cannot establish a match. |

Both Rust matching profiles wait for the two inputs to end. They compute matches from thumbnails and timing, retaining decoded pictures to send the chosen pairs downstream. For live inputs, use `phalign` with its rolling window. With `phalign=window=8` the search looks up to eight pictures ahead. The range is 1 to 32. Use `audioalign` for sound or `avalign` for a combined comparison.

### Choose a buffer for completed clips

`framealign` and the video side of `avalign` accept `buffer_mib` from 1 to 65536. The default **2,048 MiB** is shared by both inputs. At 1920×1080 and 30 fps this holds up to 345 packed 8-bit 4:2:0 pictures per side, enough for two ten-second clips. Choose `buffer_mib=384` for the previous budget. For two ten-second 1080p60 clips on a machine with enough free RAM, use 4,096 MiB.

```sh
ffmpeg-phalign -i reference.mp4 -i candidate.mp4 \
  -filter_complex '[0:v][1:v]framealign=buffer_mib=4096[r][c];[c][r]psnr[out]' \
  -map '[out]' -f null -
```

The budget counts packed 8-bit 4:2:0 picture data, about 1.5 bytes per pixel for even dimensions. The filter retains pictures as they arrive. Actual memory use can be higher due to decoder buffers, strides, cropped backing storage, features and downstream filters. An oversized setting can exhaust memory. Start with the smallest budget that covers the two clips and leave room for the rest of the graph.

Each input still has a 2,048-picture maximum. Optional regional recovery also has a separate 134,217,728-pixel limit per input. Increasing `buffer_mib` does not change either limit or the comparisons. Trim both inputs before the filter to reduce storage. Use the standalone FrameAlign file matcher for longer comparisons.

## Build

On macOS, the [Ensomnia Homebrew tap](https://github.com/groovybits/homebrew-ensomnia) builds both the patched FFmpeg with libvmaf and the matching FrameAlign CLI.

```sh
brew tap groovybits/ensomnia
brew install groovybits/ensomnia/framealign groovybits/ensomnia/ffmpeg-phalign
ffmpeg-phalign -version | head -1
ffmpeg-phalign -hide_banner -h filter=framealign
```

To confirm the new filter, look for `buffer_mib` with `default 2048` in the filter help. The version string `9.0.1-framealign-1.2.0` identifies the linked core. To update an existing Homebrew install, run `brew update` followed by `brew upgrade groovybits/ensomnia/ffmpeg-phalign`. If FFmpeg reports an unknown filter, check which executable you ran. Stock FFmpeg and the C-only build lack `framealign`. The [Rust crate](CRATE.md) builds graphs and parses logs. Running those graphs requires the patched executable.

To build from source on macOS or Linux, use a C compiler, Make, curl, patch and tar with XZ support. Install NASM for x86 assembly. Both scripts verify the FFmpeg 9.0.1 archive and leave system FFmpeg unchanged. Set `FFMPEG_ARCHIVE` to a local tar.xz file for an offline build.

### Rust and C filters together

Use matching [FFmpeg-PHAlign](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v1.2.0) and [FrameAlign](https://github.com/groovybits/framealign/tree/suite-v1.2.0) sources and a Rust compiler. From this repository, with the FrameAlign checkout next to it, run

```sh
sh build-bridge.sh ../framealign
```

[The script](build-bridge.sh) prints the path to the new `ffmpeg` executable. Use that path in place of `ffmpeg-phalign` or `./ffmpeg-phalign` in the examples. Rebuild after changing the statically linked core. This build enables a limited set of codecs and includes SSIM and PSNR. To add VMAF, install libvmaf and pkg-config and append `--enable-libvmaf` to the build command.

### C filters only

For `phash` and `phalign`, the following commands create `./ffmpeg-phalign`. Install libvmaf and pkg-config for VMAF support.

```sh
sh build.sh --enable-libvmaf
./ffmpeg-phalign -version | head -1
./ffmpeg-phalign -hide_banner -h filter=phalign
```

Omit `--enable-libvmaf` for a build without VMAF. On Apple silicon, `sh mac-build.sh` selects the smaller tested build with libvmaf, H.264, HEVC, VP9 and FFV1 decoding. Use `sh build.sh --prepare-only` to prepare the source tree.

## Reproduce a dropped picture and a black insert

From this checkout, run [demo.py](demo.py) with Python 3.10+ and a separate FFmpeg on `PATH` with `testsrc2`, FFV1 and libx264. This demo exercises the C filters. With Homebrew, run `python3 demo.py "$(command -v ffmpeg-phalign)" demo --vmaf`. For the C-only build, use the command below. Choose a new directory and omit `--vmaf` if your build lacks libvmaf.

```sh
python3 demo.py ./ffmpeg-phalign demo --vmaf
```

On the 120-frame test both files had the same length. The filter returned 119 pairs. The reference had no partner for frame 27. Candidate frame 77 was black and had no partner. The report uses zero-based indices.

| Reference | Candidate | Candidate minus reference |
| --- | --- | ---: |
| 0 through 26 | 0 through 26 | 0 |
| 28 through 77 | 27 through 76 | -1 |
| 78 through 119 | 78 through 119 | 0 |

Open `demo/results/map.json` for sections, gaps, original frame numbers, hash distances and scores. `side-by-side.mkv` places the accepted reference on the left and the candidate on the right.

## Standalone tracking profile

To reproduce the default tracking settings of `framealign reference.mkv encode.mkv` inside FFmpeg, run

```sh
ffmpeg-phalign -hide_banner -i reference.mkv -i encode.mkv \
  -filter_complex '[0:v:0][1:v:0]framealign=cli_defaults=1[a][b]' \
  -map '[a]' -map '[b]' -f null -
```

This profile uses the CLI’s median63 hash and grayscale refinement. Plain `framealign` in FFmpeg keeps its mean64 profile with additional color and temporal checks. Choose one profile per comparison. The standalone option rejects recovery, scene and gap-trace options. Rust applications can use `ffmpeg_phalign::CLI_PROFILE` in their own graphs.

Compare identical decoded inputs. Select the same programs and tracks, and apply any deinterlacing before matching. The filter buffers both inputs until EOF and accepts limited-range 8-bit 4:2:0 with up to 2,048 pictures per input and a [shared picture budget](#choose-a-buffer-for-completed-clips). Format conversion can change the pictures. A gap means the matcher did not verify a partner. Check the source before attributing a gap to a lost picture.

For high-depth sources, FFmpeg may insert a format conversion before the filter while the standalone CLI builds thumbnails directly from the higher precision source. Use `-noauto_conversion_filters` to catch a hidden conversion. For matching only, create each working copy once and feed those same copies to both tools. For example, for a progressive, limited-range input use

```sh
ffmpeg -n -i source.mov -map 0:v:0 -an -vf format=yuv420p -c:v ffv1 -fps_mode passthrough working.mkv
```

Keep the original depth and transfer characteristics for quality assessment. A working copy made this way still has its original transfer function. This step does not tone-map HDR to SDR.

See [picture preparation and format checks](https://github.com/groovybits/videobench/blob/suite-v2.1.0/PICTURE-QUALITY.md).

<details>
<summary>Check output counts, pair metadata and matched quality</summary>

## Delivery and matched quality in Perception Studio 2.1.0

The Rust-backed filter reports the planned pair count and when it dispatches a pair. A later filter can trim either output. Count the pictures at the end of the graph to see what reached the file. [Check output delivery](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/verify_delivery.py).

For standalone `framealign --vmaf`, use two tagged, progressive 1080p BT.709 SDR MP4s with 1–345 frames each. Follow the [paired FFmpeg build and CLI instructions](https://github.com/groovybits/videobench/blob/suite-v2.1.0/NATIVE-VMAF.md). Open the result in VideoBench to inspect gaps and individual scores.

The [native `phalign` filter](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/vf_phalign.c#L583-L601) and the [Rust-backed `framealign` filter](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/vf_framealign.c#L506-L539) attach `lavfi.phalign.*` metadata to both pictures of each emitted pair. Use `reference` and `candidate` for source indices. With `framealign=scenes=1`, the metadata also identifies scenes and recurring shots. For skipped pictures, inspect the input stream or the gap report.

[Pair reports](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/README.md#export-a-limited-set-of-pairs) cover output limits, unmatched spans, clocks and field changes. [FFmpeg output tests](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/verify_drain.py) show how to trim one output without truncating the other.

</details>

<details>
<summary>Check pictures in VideoBench and repeat an encoding experiment</summary>

In VideoBench, open [TapeDeck](https://github.com/groovybits/tapedeck/tree/suite-v1.1.0) or load the reference in **A** and the encode in **B**. If automatic analysis is off, choose **Analyze**. Drag the wipe across an edge and step through nearby pairs. Turn on **Gaps** and choose **Next gap** to inspect unmatched pictures.

For a separate measurement on supported recordings, choose **VMAF → Run VMAF**. Check how many pictures contributed to the score, then select **Worst pair**. The browser preview and VMAF use different capture paths. Their pair counts can differ.

[Run an encoding experiment](https://github.com/groovybits/videobench/blob/suite-v2.1.0/EXPERIMENTS.md) on Mac or from the command line. Choose a clip or a full master, compare H.264 or HEVC settings and repeat a saved run. Each encode can have its own size, frame rate and AAC bitrate.

</details>

<details>
<summary>C filter examples, scoring and test commands</summary>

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

The native filter retains the current picture, `window` future positions and three additional pictures per input. The window defaults to 8 and ranges from 1 to 32. Larger values use more decoded frame memory. It ranks pooled luma thumbnails, checks both directions and applies the hash limit. A new inexact alignment needs three consecutive matching pictures. The two queues advance together if no pair qualifies. A long offset can remain unresolved.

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

</details>

<details>
<summary>Use an external Rust frame map with standard FFmpeg filters</summary>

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

</details>

<details>
<summary>Rust dependencies, audio integration and the VMAF demo</summary>

## Cargo and the VMAF demo

The [audio-enabled release](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/AUDIO.md) pairs the standalone CLI with the custom FFmpeg build. Picture alignment still works without audio. Use `framealign --audio-align` for sound, `--audio-fingerprints` for acoustic landmarks or `--av-align` to measure how the sync changed between two copies. Audio inputs are limited to 12 seconds per side. The [tests](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/test_audioalign.py) check both input orders and the aligned samples.

The [0.1.0-alpha.3 FFmpeg source preview](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.3) contains both filters and a runnable comparison. [ffmpeg-phalign 1.2.0](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v1.2.0/CRATE.md) is the separate Rust library for composing filter graphs and parsing matches. The graph needs a patched FFmpeg with libvmaf.

```sh
cargo install --git https://github.com/groovybits/framealign.git --tag suite-v1.2.0 --locked --root ./demo-tools framealign
```

```toml
[dependencies]
framealign = { git = "https://github.com/groovybits/framealign.git", tag = "suite-v1.2.0" }
ffmpeg-phalign = { git = "https://github.com/groovybits/ffmpeg-phalign.git", tag = "suite-v1.2.0" }
```

[framealign 1.2.0](https://github.com/groovybits/framealign/tree/suite-v1.2.0) provides the matching library and CLI. Cargo leaves your system FFmpeg unchanged. [Watch the demo and download both videos](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.3) or [run the comparison](https://github.com/groovybits/ffmpeg-phalign/blob/d27498a12d40538e8653872e1af95dcb637e0ba8/VMAF-DEMO.md). The same 136 surviving delivery frames scored 44.80 by timestamp and 98.12 after matching. Eight source pictures were still missing.

**AudioAlign and AVAlign source**

- Rust · [Rust audio matcher](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/audio.rs) · [Fingerprints](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/fingerprints.rs) · [CLI](https://github.com/groovybits/framealign/blob/dafd1d954afe02e0ea36bc1f96efbc04d309e056/audio_cli.rs)
- Filters · [FFmpeg AudioAlign](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/af_audioalign.c) · [FFmpeg AVAlign](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/vf_framealign.c#L770-L781)
- Verification · [Build and run](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/AUDIO.md) · [Tests](https://github.com/groovybits/ffmpeg-phalign/blob/719721a35173b426fb98b5aae87970b044f40fe0/test_audioalign.py)

[ffmpeg-phalign 1.2.0](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v1.2.0/CRATE.md) provides Rust helpers for video and audio filters and includes their source and patches. Cargo leaves FFmpeg unchanged. [Check the packages against a known edit](crate-test/).

</details>

## Limits

The C matcher recovered 273 of 2,172 expected pairs across twelve edited, downscaled H.264 comparisons on six short local excerpts. SADD did not increase recovery on those excerpts. Their six even-versus-odd controls yielded no pairs. The test set guided tuning. Static holds, heavy compression, repeated material and long trims can produce very low coverage. A short window can also accept a wrong picture. Check the map before interpreting a score. Skipping difficult pictures can bias averages upward, and joining unrelated intervals can affect temporal features in VMAF.

## Development

I used AI to implement the filters, write the comparison scripts and run tests.

[Changelog](CHANGELOG.md) · [Reproduce the tests](CHANGELOG.md#reproduce-the-tests) · [All commits](https://github.com/groovybits/ffmpeg-phalign/commits/main/) · [Development roadmap](https://github.com/groovybits/videobench/blob/main/ROADMAP.md)

<details>
<summary>Compare by position on a verified one-to-one encode</summary>

## Compare by position

Choose this mode only when you have independently verified that each input picture has exactly one output picture in the same order. Equal frame counts or timestamps alone cannot establish this. Check that `ffmpeg-phalign -hide_banner -h filter=framealign` lists `alignment`. The default is `on`.

```sh
ffmpeg-phalign -hide_banner -i reference.mkv -i encode.mkv \
  -filter_complex '[0:v:0][1:v:0]framealign=alignment=off:gap_spans=1[ref][enc];[enc][ref]psnr[quality]' \
  -map '[quality]' -f null -
```

Position 0 goes with position 0, then 1 with 1, until one input ends. Both outputs use the reference clock. Original timestamps stay on both frames. Use matching geometry and picture formats for PSNR. A dropped picture, insertion or rate conversion can shift every later comparison. Switch back to recognition to investigate.

The filter skips the Rust matcher and keeps one pending picture per input. At EOF it reports the longer input’s remaining pictures as a tail. `gap_spans=1` adds half-open tail ranges. `max_pairs` limits the number sent downstream and reports those omissions separately. Let both inputs finish to obtain the totals. A consumer stopping early can prevent a final count.

Both outputs carry `lavfi.phalign.source=index`, `lavfi.phalign.alignment=off` and `lavfi.phalign.measured=0`. There is no hash distance. A PSNR or VMAF score describes the supplied positions and cannot confirm a match. Rust callers can use `ffmpeg_phalign::INDEX_PROFILE`. The `parse_pair` helper ignores position records. This mode applies only to `framealign`. Combining it with recognition or analysis options stops the graph with an error.

Run `python3 test_alignment_off.py /path/to/ffmpeg` to check order, timestamps, unequal lengths, output limits and metadata.

</details>

## Verification

**[Alignment Benchmark 1.0](benchmark/README.md)** · [Initial results](benchmark/RESULTS.md) · [Per-case results](benchmark/evidence/cases.csv)

<details>
<summary>Earlier comparisons and reproducible checks</summary>

**0.4.0 · Previous native benchmark** · Across [386 fixed comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/1cf06802838c06a83dd5d06029620431906cd1d7/benchmark/experiments/studio04/RESULTS.md), the CLI and the Rust-backed FFmpeg filter recovered 22,840 of 33,719 eligible pairs (67.74%), up from 20,412 (60.54%). They kept every previously correct pair with no wrong or duplicate pairs observed in either input order. On the 210 evaluation cases alone, coverage rose from 58.16% to 63.77%. These results cover optional regional recovery on short files. Browser previews, live inputs and the C `phalign` filter have separate behavior.

[Reproduce the frame matching checks](https://github.com/groovybits/ffmpeg-phalign/tree/1cf06802838c06a83dd5d06029620431906cd1d7/benchmark/experiments/studio04)

[Earlier baseline](https://github.com/groovybits/ffmpeg-phalign/blob/19363470a2092dee390c783d71be6defa2ca12b8/benchmark/experiments/beta6/RESULTS.md) · [Broadcast format checks](https://github.com/groovybits/videobench/blob/main/tests/broadcast/BROADCAST.md) · [Audio on and off](https://github.com/groovybits/ffmpeg-phalign/blob/19363470a2092dee390c783d71be6defa2ca12b8/benchmark/experiments/audio-assist/RECOVERY.md)

[Native baseline source](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.2) · [FrameAlign research log](https://github.com/groovybits/framealign/blob/main/RESEARCH.md)

</details>

<details>
<summary>How the Rust integration evolved</summary>

## In-process Rust experiment

The following links document earlier experiments. For the matching suite sources, use the [1.2.0 adapter](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v1.2.0).

The [research branch](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/BRIDGE.md) adds a two-output `framealign` filter that uses the [bridge.12 Rust matcher](https://github.com/groovybits/framealign/tree/7d5d48b832463943b547c349255408aec2ddcd09). An [early gap test](https://github.com/groovybits/ffmpeg-phalign/blob/9c47a7cf8af4c06c9484a9a818614590d0d3aa20/BRIDGE.md) recovered the full sequence after a 1,200-frame insertion. In [192 generated comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/a9029d655d65533cffab89d6cea2bc9bf91afb12/SEQUENCE.md), the tested CLI and filter agreed on their frame maps, including the remaining mistakes.

[Color timing study and test commands](https://github.com/groovybits/ffmpeg-phalign/blob/88b55af576725161e899a1862fdd13e76a4a2f57/CHROMA-GUARD.md) · The optional guard withheld 831 wrong pairs while keeping all 3,707 correct pairs on 198 generated stress comparisons.

[Replay test and results](https://github.com/groovybits/ffmpeg-phalign/blob/73609130235376b47df770274174287d3da5871e/REPLAYS.md) · The optional replay check withholds ambiguous occurrences before quality scoring.

</details>

By Christi Kennedy · [Perception Studio](https://github.com/groovybits/videobench) · [Ensomnia Labs](https://ensomnia.net/lab/)

## Get involved

[Ask a setup question](https://github.com/groovybits/videobench/discussions/categories/q-a) or [report a filter bug](https://github.com/groovybits/ffmpeg-phalign/issues/new/choose). Include the first line of `ffmpeg-phalign -version`, your OS and architecture, the filter graph, the first unexpected pair and how many frames reached each output.

Reports are public. Use [generated clips](CONTRIBUTING.md) and remove private paths, URLs and credentials. For a browser-only problem, use [VideoBench support](https://ensomnia.net/lab/support/).

[Architecture and runbooks](https://github.com/groovybits/videobench/tree/main/docs/studio) · [Contributor guide](CONTRIBUTING.md) · [Release guide](RELEASING.md) · [Project wiki](https://github.com/groovybits/ffmpeg-phalign/wiki)

## License

Copyright (c) 2026 Christi Kennedy. [LGPL-2.1-or-later](LICENSE). See [NOTICE](NOTICE).
