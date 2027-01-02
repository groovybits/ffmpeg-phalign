# FFmpeg PHAlign release history

[GitHub releases](https://github.com/groovybits/ffmpeg-phalign/releases) · [All suite releases](https://github.com/groovybits/videobench/releases)

Each entry below points to an existing source tag. A suite release can reuse the same component. Older entries also cover source tags without standalone packages.

## suite-v1.2.0

**Compare ten seconds of 1080p30 with the default buffer**

The combined build now gives `framealign` and the video side of `avalign` a shared **2,048 MiB** picture budget across both inputs. Two ten-second 1920×1080 clips at 30 fps fit at 8-bit 4:2:0. Memory grows as frames arrive. Leave room for decoder and filter overhead.

Use `framealign=buffer_mib=384` to restore the previous budget or `framealign=buffer_mib=4096` for more room. The range is 1–65,536 MiB. The separate limits of 2,048 frames per input and 134,217,728 pixels per input for optional regional recovery still apply.

On a generated 1080p30 test with one picture removed, the default recovered all 299 expected pairs. After the gap, reference picture 101 matched candidate 100. All 299 reached libvmaf.

Build with FrameAlign 1.2.0 and FFmpeg 9.0.1. For continuous input, use the separate rolling `phalign` filter. It now holds one additional picture per input to verify four-picture gaps. The search window remains 1–32 pictures.

[Build and usage](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v1.2.0/README.md#choose-a-buffer-for-completed-clips) · [Test the default](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v1.2.0/test_buffer.py) · [FrameAlign core](https://github.com/groovybits/framealign/tree/suite-v1.2.0)

## suite-v1.1.0

**Review repeated scenes in completed recordings**

Build the combined filter with FrameAlign 1.1.0. For two complete recordings, `framealign=file_recovery=1:guard_replays=1` can withhold repeated passages after long edits. Check the gaps and original positions before scoring. Short repeats can still pass. The ordinary filter settings and independent PHAlign filter are unchanged.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v1.1.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v1.1.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v1.1.0)

## suite-v1.0.0

**Compare recordings with the coordinated FrameAlign core**

Use FrameAlign 1.0.0 with FFmpeg to check corresponding pictures in completed recordings. Review gaps and original timestamps before measuring quality. The independent PHAlign filter retains its existing behavior.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v1.0.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v1.0.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v1.0.0)

## suite-v0.9.0

**Review frame timing in the recording workflow**

Use the Rust-backed FrameAlign filter with the matching 0.9.0 core for completed files. Compare reported frame positions before scoring an export. The standalone PHAlign implementation is unchanged.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.9.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.9.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.9.0)

## suite-v0.8.0

**Follow picture timing through frame rate changes**

On completed recordings, enable file recovery and the optional rate map in the Rust-backed FrameAlign filter to review repeated pictures across different input rates. Keep unpaired positions visible when interpreting scores. The native PHAlign filter remains available separately.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.8.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.8.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.8.0)

## suite-v0.7.0

Perception Studio 0.7.0 pairs FFmpeg PHAlign 0.7.0 with VideoBench 0.7.0.

Use `framealign=alignment=off` for inputs independently verified to have the same picture order. Positional pairs carry no match distance. The filter reports extra input frames separately from `max_pairs` omissions. Content matching remains the default.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.7.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.7.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.7.0)

## suite-v0.6.0

Suite 0.6.0 used FFmpeg PHAlign 0.6.0.

The Rust-backed filter gained `framealign=cli_defaults=1` for the standalone tracking settings. The native `phalign` filter could recover a short, equal-length gap between accepted pairs when every visible plane matched byte for byte and no competing sample blocked recovery.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.6.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.6.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.6.0)

## suite-v0.5.0

Suite 0.5.0 used the same FFmpeg PHAlign 0.4.0 source as suite 0.4.0.

VideoBench kept the current gap in view across encode changes. Reopening the same VMAF result preserved the review conversation.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.5.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.5.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.5.0)

## suite-v0.4.0

Suite 0.4.0 used FFmpeg PHAlign 0.4.0.

The Rust-backed `framealign` filter used regional detail and neighboring motion on completed recordings. It applied interior matches before checking timing, in the same order as the CLI. The C `phalign` matcher stayed unchanged.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.4.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.4.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.4.0)

## suite-v0.3.0

Suite 0.3.0 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.3.

VideoBench connected transport inspection to a local encoding queue. Users could compare completed variants and reopen a saved review with its timing checked.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.3.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.3.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.3.0)

## suite-v0.2.3

Suite 0.2.3 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0.

VideoBench linked transport recordings to verified arrival reports. Local workers could run and retry encodes, with settings and cues preserved in TapeDeck.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.3) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.3/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.3)

## suite-v0.2.0

Suite 0.2.0 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-rc.1.

The first stable 0.2 suite retained the release candidate’s matching behavior. VideoBench paired gap and audio timing review with offline VMAF and saved experiments.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0)

## suite-v0.2.0-rc.1

Suite 0.2.0-rc.1 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-beta.16.

The release candidate combined gap review, A/V drift inspection and offline VMAF on completed files. A missing match by itself could not establish that a frame was dropped.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-rc.1) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-rc.1/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-rc.1)

## suite-v0.2.0-beta.16

Suite 0.2.0-beta.16 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-beta.15.

VideoBench improved cancellation of queued deletions in Saved results. Users could reopen stored comparisons and reports after a player upgrade.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.16) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.16/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.16)

## suite-v0.2.0-beta.15

Suite 0.2.0-beta.15 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-beta.14.

VideoBench added short feed captures and arrival reports. Users could reopen a recording to inspect decoder output and run offline comparisons.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.15) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.15/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.15)

## suite-v0.2.0-beta.14

Suite 0.2.0-beta.14 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-beta.13.

VideoBench introduced blind ratings at shared reference times. It kept personal votes and notes separate from objective measurements.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.14) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.14/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.14)

## suite-v0.2.0-beta.13

Suite 0.2.0-beta.13 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-beta.12.

VideoBench could show available unpaired pictures around a gap while keeping them out of the score. The report also identified large differences among paired preview pictures.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.13) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.13/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.13)

## suite-v0.2.0-beta.12

Suite 0.2.0-beta.12 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-beta.11.

VideoBench could fit a lower-resolution encode to its reference for offline VMAF. The timing view kept clock gaps separate from scoreable pairs.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.12) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.12/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.12)

## suite-v0.2.0-beta.11

Suite 0.2.0-beta.11 used the same FFmpeg PHAlign 0.2.0-beta.10 source as suite 0.2.0-beta.10.

VideoBench linked matched pictures to MPEG-TS packets, program and PID changes, clock readings and continuity errors in imported reports.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.11) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.11/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.11)

## suite-v0.2.0-beta.10

Suite 0.2.0-beta.10 used FFmpeg PHAlign 0.2.0-beta.10.

The adapter paired with FrameAlign 0.3.0-beta.10 and retained Beta 9 filter behavior. VideoBench added local encoding experiments with independent size, frame rate and AAC settings for each output.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.10) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.10/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.10)

## suite-v0.2.0-beta.9

Suite 0.2.0-beta.9 used FFmpeg PHAlign 0.2.0-beta.9.

The Rust-backed filter distinguished planned pairs from pictures sent downstream. Either output could be trimmed independently, so the final output count remained the way to check how many pictures were saved.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.9) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.9/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.9)

## suite-v0.2.0-beta.8.1

Suite 0.2.0-beta.8.1 used the same FFmpeg PHAlign 0.2.0-beta.8 source as suite 0.2.0-beta.8.

VideoBench added local saves for preview pictures, measurements and personal ratings. Reopening a comparison required the same files and timing settings. CSV export provided a separate record.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.8.1) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.8.1/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.8.1)

## suite-v0.2.0-beta.8

Suite 0.2.0-beta.8 used FFmpeg PHAlign 0.2.0-beta.8.

Trimming one aligned video output allowed the other to keep running. Pair limits applied after matching. Reports could flag gap spans, quiet intervals, clock jumps, rate changes and field order.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.8) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.8/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.8)

## suite-v0.2.0-beta.7

Suite 0.2.0-beta.7 used FFmpeg PHAlign 0.2.0-beta.7.

The adapter paired with FrameAlign 0.3.0-beta.7. Using the filters required an FFmpeg build with the matching patch. The matcher stayed the same, and timing measurements covered bounded recordings.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.7) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.7/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.7)

## suite-v0.2.0-beta.6

Suite 0.2.0-beta.6 used FFmpeg PHAlign 0.1.0-alpha.6.

The Rust-backed filter checked consecutive picture changes to recover pairs with matching clocks. Timing alone could not establish a pair. The filter emitted 8-bit video with subsampled chroma, so the original master remained necessary for precision checks.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.6) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.6/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.6)

## suite-v0.2.0-beta.5

Suite 0.2.0-beta.5 used FFmpeg PHAlign 0.1.0-alpha.6.

On completed files of up to 256 pictures per side, the Rust-backed filter could recover gaps in half-rate or double-rate sequences. Three timing anchors and nine picture regions supported the search. Each pair still needed whole-frame and color checks.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.5) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.5/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.5)

## suite-v0.2.0-beta.4

Suite 0.2.0-beta.4 used FFmpeg PHAlign 0.1.0-alpha.6.

The Rust-backed filters checked neighboring motion in quiet scenes. Optional audio could support timing after a cut that halved or doubled the frame rate. The pictures still had to confirm the match.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.4) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.4/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.4)

## suite-v0.2.0-beta.3

Suite 0.2.0-beta.3 used FFmpeg PHAlign 0.1.0-alpha.6.

The Rust-backed filter used bridge.14 to check decoded picture regions. Alternating motion that indicated reversed field timing could block an isolated match.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.3) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.3/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.3)

## suite-v0.2.0-beta.2

Suite 0.2.0-beta.2 used the same FFmpeg PHAlign 0.1.0-alpha.6 source as suite 0.2.0-beta.1.

VideoBench added per-deck traces for whole-picture and regional motion. The traces retained each source clock and stayed outside scoring.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.2) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.2/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.2)

## suite-v0.2.0-beta.1

Suite 0.2.0-beta.1 used FFmpeg PHAlign 0.1.0-alpha.6.

The patched `framealign` and `avalign` filters gained `file_recovery=1` for completed files. This mode buffered both inputs and could retry a long gap while preserving accepted pairs. It could not run with `relock=1`.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.1) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.1/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.1)

## suite-v0.2.0-alpha.2

Suite 0.2.0-alpha.2 used the same FFmpeg PHAlign 0.1.0-alpha.5 source as suite 0.2.0-alpha.1.

VideoBench let users set a start time for each file and inspect the decks independently. The player withheld comparison scores when it could not verify overlap.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-alpha.2) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-alpha.2/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-alpha.2)

## suite-v0.2.0-alpha.1

Suite 0.2.0-alpha.1 used FFmpeg PHAlign 0.1.0-alpha.5.

The first suite alpha paired the FFmpeg filters with FrameAlign bridge.12. The filter set covered picture matching, audio alignment and relative A/V timing. The native matcher stayed unchanged.

[Suite release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-alpha.1) · [Source versions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-alpha.1/suite.json) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-alpha.1)

## v0.1.0-alpha.5

This research prerelease paired the FFmpeg filters with FrameAlign bridge.12. The Rust-backed `framealign` filter buffered both inputs and passed matched pictures downstream after both files ended. The first two suite alphas used this source.

[Suite Alpha 1](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-alpha.1) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/v0.1.0-alpha.5)
