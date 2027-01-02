# PHAlign for FFmpeg · Changelog

By [Christi Kennedy](https://github.com/groovybits) · [Interactive frame map](https://ensomnia.net/lab/#framealign)

[Run the tests](#reproduce-the-tests) · [Latest commits](https://github.com/groovybits/ffmpeg-phalign/commits/main/) · [Releases](https://github.com/groovybits/ffmpeg-phalign/releases) · [Latest research commits](https://github.com/groovybits/ffmpeg-phalign/commits/research/rust-bridge)

## 1.2.0 · Compare ten seconds of 1080p30 with the default buffer

The combined build now gives `framealign` and the video side of `avalign` a shared **2,048 MiB** picture budget across both inputs. Two ten-second 1920×1080 clips at 30 fps fit at 8-bit 4:2:0. Memory grows as frames arrive. Leave room for decoder and filter overhead.

Use `framealign=buffer_mib=384` to restore the previous budget or `framealign=buffer_mib=4096` for more room. The range is 1–65,536 MiB. The separate limits of 2,048 frames per input and 134,217,728 pixels per input for optional regional recovery still apply.

On a generated 1080p30 test with one picture removed, the default recovered all 299 expected pairs. After the gap, reference picture 101 matched candidate 100. All 299 reached libvmaf.

Build with FrameAlign 1.2.0 and FFmpeg 9.0.1. For continuous input, use the separate rolling `phalign` filter. It now holds one additional picture per input to verify four-picture gaps. The search window remains 1–32 pictures.

## 1.1.0 · Review repeated scenes in completed recordings

Build the combined filter with FrameAlign 1.1.0. For two complete recordings, `framealign=file_recovery=1:guard_replays=1` can withhold repeated passages after long edits. Check the gaps and original positions before scoring. Short repeats can still pass. The ordinary filter settings and independent PHAlign filter are unchanged.

## 1.0.0 · Compare recordings with the coordinated FrameAlign core

Use FrameAlign 1.0.0 with FFmpeg to check corresponding pictures in completed recordings. Review gaps and original timestamps before measuring quality. The independent PHAlign filter retains its existing behavior.

## 0.9.0 · Review frame timing in the recording workflow

Use the Rust-backed FrameAlign filter with the matching 0.9.0 core for completed files. Compare reported frame positions before scoring an export. The standalone PHAlign implementation is unchanged.

## 0.8.0 · Follow picture timing through frame rate changes

On completed recordings, enable file recovery and the optional rate map in the Rust-backed FrameAlign filter to review repeated pictures across different input rates. Keep unpaired positions visible when interpreting scores. The native PHAlign filter remains available separately.

## 0.7.0 · Compare by position

* Use `framealign=alignment=off` or the Rust `INDEX_PROFILE` for known one-to-one inputs. Index records have no match distance. The filter reports extra frames on either input separately from `max_pairs` omissions. Ordinary recognition remains on.
* Pair this adapter with FrameAlign 0.7.0. [Check the position control](README.md#compare-by-position) on a patched build with `python3 test_alignment_off.py /path/to/ffmpeg`.

## 0.6.0 · Rust-backed FrameAlign

* Use [the standalone profile](README.md#standalone-tracking-profile) for the same matching settings as the ordinary Rust CLI. The filter rejects conflicting options. Check both orders with `python3 test_cli_defaults.py /path/to/ffmpeg /path/to/framealign`.
* The bridge build includes MPEG-TS input and MPEG-2 video decoding. The paired Rust core can recover a continuous program beneath independently moving lower graphics with regional recovery enabled.

## 0.6.0 · Native PHAlign

* The native `phalign` filter can recover a short run of identical decoded pictures between accepted pairs. The gap must be the same length on both sides. Every visible plane of each pair through the next anchor must match byte for byte. A flat picture or a competing identical sample grid blocks this recovery.
* Run [the six-picture test](test_exact_gap.py) against a build from this source. It checks both input orders for a trim, a missing frame, repeats, missing anchors and single-byte differences in luma and chroma.

## 0.4.0 · Frame matching in completed files

* Five [variable timestamp cases](https://github.com/groovybits/ffmpeg-phalign/tree/main/benchmark/experiments/studio04#variable-timestamps) rose from 220/450 to 424/450 correct pairs. The shorter recording can skip clock ticks. Each new match still requires a unique reciprocal picture match and movement in at least two regions. The FFmpeg Rust bridge now applies interior matches before checking timing, in the same order as the CLI.

* Five separate [30 to 25 fps development cases](https://github.com/groovybits/ffmpeg-phalign/tree/main/benchmark/experiments/studio04#frame-rate-conversion) rose from 232 to 452 correct pairs out of 500. The timing pattern must agree with mutual picture matches and neighboring motion. Both input orders retained all 232 pairs with no wrong additions.

* Rebuild the FFmpeg `framealign` filter with the development Rust library for stronger regional recovery on compressed pictures and reversed field timing. The C `phalign` matcher and Cargo graph helpers are unchanged.
* Add [an offline comparison runner](benchmark/experiments/studio04/check.py) that checks picture identities, retained distances, input reversal and both FFmpeg outputs.
* Across [386 fixed comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/1cf06802838c06a83dd5d06029620431906cd1d7/benchmark/experiments/studio04/RESULTS.md), the CLI and the Rust-backed FFmpeg filter recovered 22,840 of 33,719 eligible pairs (67.74%), up from 20,412 (60.54%). They kept every previously correct pair with no wrong or duplicate pairs observed in either input order. On the 210 evaluation cases alone, coverage rose from 58.16% to 63.77%. These results cover optional regional recovery on short files. Browser previews, live inputs and the C `phalign` filter have separate behavior.

## [Perception Studio 0.3.0](https://github.com/groovybits/videobench/releases/tag/suite-v0.3.0)

* The [suite manifest](https://github.com/groovybits/videobench/blob/suite-v0.3.0/suite.json) pins `framealign 0.3.0-beta.10` and `ffmpeg-phalign 0.2.0-beta.10`. Native matching behavior stayed the same. [Released matching checks](https://github.com/groovybits/videobench/blob/suite-v0.3.0/tests/suite/RC1.md).

## [Perception Studio 0.2.0](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0)

* The guide distinguishes the C `phalign` filter from the Rust-backed `framealign` filter and shows how to compare measured scores with the pictures in VideoBench. [Reproduce the native frame matching checks](https://github.com/groovybits/videobench/blob/suite-v0.2.0/tests/suite/RC1.md). Package versions and matching behavior are unchanged.

## [Suite Beta 12](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.12)

* The [Beta 12 manifest](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.12/suite.json) keeps the native packages at [framealign 0.3.0-beta.10](https://github.com/groovybits/framealign/tree/bfa78219eb820e68fef1f4b5ddecbab8479fb59f) and [ffmpeg-phalign 0.2.0-beta.10](https://github.com/groovybits/ffmpeg-phalign/tree/719721a35173b426fb98b5aae87970b044f40fe0). The matching defaults are unchanged.
* Open [Alpine Light in TapeDeck](https://ensomnia.net/hls-video-gallery/bench.html#tape-alpine) and choose **Load both → VMAF → Run VMAF**. GroovyVideoBench fits the 180p encode to the 360p reference for offline scoring. Check how many pairs matched before interpreting the score.

## [Suite Beta 10](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.10)

* Keep the original size and clock or choose [scaling, frame rate and optional AAC](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.10/EXPERIMENTS.md#scale-change-frame-rate-and-add-audio) per output in GroovyVideoBench.
* [ffmpeg-phalign 0.2.0-beta.10](https://crates.io/crates/ffmpeg-phalign/0.2.0-beta.10) pairs with [framealign 0.3.0-beta.10](https://crates.io/crates/framealign/0.3.0-beta.10). The [FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v0.2.0-beta.10/BRIDGE.md#reproduce-the-build) uses the same Rust matcher and filter behavior as Beta 9. The Cargo helper constructs graphs and reads reports. The patched FFmpeg executable is a separate build.
* [Run an encoding experiment](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.10/EXPERIMENTS.md) with the separate GroovyVideoBench runner. Choose a clip or a whole master, compare H.264 or HEVC at a target bitrate or constant quality, and repeat saved runs on Mac or from the command line.

## December 23, 2026 · [Suite Beta 9](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.9)

* The [Beta 9 adapter](https://github.com/groovybits/ffmpeg-phalign/blob/b3ebbab47f0c412bb9d933e02752f2322a950082/vf_framealign.c) distinguishes the planned pair count from the pairs it dispatches. Check the downstream output to count pictures actually written. The [comparison helper](https://github.com/groovybits/ffmpeg-phalign/blob/b3ebbab47f0c412bb9d933e02752f2322a950082/compare.py) publishes a map only after a successful write. [Delivery checks](https://github.com/groovybits/ffmpeg-phalign/blob/b3ebbab47f0c412bb9d933e02752f2322a950082/verify_delivery.py) · [Interruption checks](https://github.com/groovybits/ffmpeg-phalign/blob/b3ebbab47f0c412bb9d933e02752f2322a950082/verify_cancel.py).
* Pair [ffmpeg-phalign 0.2.0-beta.9](https://crates.io/crates/ffmpeg-phalign/0.2.0-beta.9) with [framealign 0.3.0-beta.9](https://crates.io/crates/framealign/0.3.0-beta.9). The [native quality workflow](https://github.com/groovybits/videobench/blob/cfe8d4ce105ffa1635be0b8058c218bf35873baa/NATIVE-VMAF.md) requires a patched FFmpeg with libvmaf. Matching defaults are unchanged.

## Development · Beta 9.1

* [Check final maps](https://github.com/groovybits/ffmpeg-phalign/blob/e4816163b2a0b3d00893fae4578358ee0384f6fd/verify_delivery.py) in both input orders. Interruptions, duplicate or incomplete metric rows, failed writes and late errors must leave no finished map. The [development helper](https://github.com/groovybits/ffmpeg-phalign/blob/e4816163b2a0b3d00893fae4578358ee0384f6fd/compare.py) publishes a complete file without replacing another writer’s result.

* The [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/blob/aae379d96d532479c72ea9aa95434331ac8c242c/vf_framealign.c#L484) labels the output plan and per-pair dispatch. A delivered count must come from the consumer. [Replay the interruption check](https://github.com/groovybits/ffmpeg-phalign/blob/aae379d96d532479c72ea9aa95434331ac8c242c/verify_cancel.py) in both orders. [The reader](https://github.com/groovybits/ffmpeg-phalign/blob/aae379d96d532479c72ea9aa95434331ac8c242c/verify_pair_output.py) also accepts Beta 8 logs. These labels have not shipped.

## December 23, 2026 · [Suite 8.1](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.8.1)

* The player update keeps the Beta 8 native pair. Clarified the [working formats and checks](https://github.com/groovybits/videobench/blob/main/PICTURE-QUALITY.md) for scaling, field handling, range and depth. No change to matching or released packages.

## December 23, 2026 · [Beta 8](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.8)

* [FrameAlign 0.3.0-beta.8](https://github.com/groovybits/framealign/tree/1102fe8d54f566ca561d9726872af10450d6786f) adds optional pair limits, timeline events, gap spans and [clock reports](https://github.com/groovybits/ffmpeg-phalign/blob/5207c1717d9a778e74d006c3a26dbacbbceddac9/verify_clock_runs.py). The generated checks cover 583 timestamps on 11 sources.
* [FFmpeg PHAlign 0.2.0-beta.8](https://github.com/groovybits/ffmpeg-phalign/tree/5207c1717d9a778e74d006c3a26dbacbbceddac9) keeps the second consumer running after a one-sided trim. [Reproduce 74 checks](https://github.com/groovybits/ffmpeg-phalign/blob/5207c1717d9a778e74d006c3a26dbacbbceddac9/verify_drain.py). The test harness now derives both archive names from Cargo manifests.

## December 23, 2026 · Beta 8 development · Read the clocks

* The [CLI](https://github.com/groovybits/framealign/blob/5816f2bd74d3eddcce1a1fab304abea67dfb65cb/README.md#read-the-clocks-and-field-order) and both Rust-backed filters can report observed cadence, field order and non-unit steps through the full map. A compatible rate alone cannot prove a conversion.
* [Reproduce the controls](https://github.com/groovybits/ffmpeg-phalign/blob/15a605d6211cfb3ac33101966c69b736b1a0634f/verify_clock_runs.py) with `python3 verify_clock_runs.py build/check` in the paired FFmpeg checkout. The 11 synthetic inputs covered 583 decoded timestamps. Both output hashes and timestamps stayed unchanged with reporting enabled.

## December 23, 2026 · Beta 8 development · Timeline observations

* The [CLI](https://github.com/groovybits/framealign/blob/438325e3879635ddb51c8fd87959b46bc339173d/README.md#read-the-timeline) and [Rust-backed filters](https://github.com/groovybits/ffmpeg-phalign/blob/98c30c93313a3710777e675a153ecb08040bf8e7/README.md#read-the-timeline) can report quiet intervals, equal thumbnails, clock changes and gaps on both sides. A gap can have multiple causes. No observation changes the pair map.
* [Generated checks](https://github.com/groovybits/ffmpeg-phalign/blob/98c30c93313a3710777e675a153ecb08040bf8e7/verify_timeline.py) passed 16 CLI cases, 20 filter cases and a delayed clock. With seven pairs exported, both orders still reported the eight changed pictures at indices 22 through 29. Turning the report on preserved the original rows, timestamps and output hashes. The released Beta 7 tools are unchanged.

## December 22, 2026 · Beta 7 packages

* [FrameAlign 0.3.0-beta.7](https://crates.io/crates/framealign/0.3.0-beta.7) and [FFmpeg PHAlign 0.2.0-beta.7](https://crates.io/crates/ffmpeg-phalign/0.2.0-beta.7) are on crates.io. Both downloaded archives match the reviewed packages. FrameAlign provides the library and CLI. The FFmpeg filters require a paired FFmpeg build. See the [five-project manifest](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.7/suite.json).

## December 22, 2026 · Beta 8 development · Output controls

* The [development filters](https://github.com/groovybits/ffmpeg-phalign/blob/ad2510ca2a1d598869d9d87a70bd66dcb297f51c/README.md#video-pair-output-controls) now support `max_pairs` and `gap_spans`. Both video outputs follow the same limit. AVAlign keeps the audio and clock measurement intact. See the [corresponding CLI](https://github.com/groovybits/framealign/blob/b1406f5bd4be87f9b1a8d243a0355def526c5099/README.md#export-a-limited-set-of-pairs).
* The [generated check](https://github.com/groovybits/ffmpeg-phalign/blob/ad2510ca2a1d598869d9d87a70bd66dcb297f51c/verify_pair_output.py) passed 18 video cases and two A/V cases. Eight default comparisons matched the [Beta 7 release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.7). These options are on the development branches only.

## December 22, 2026 · Capture phase controls

* [46 generated comparisons](benchmark/experiments/beta8/README.md) test whether equal-rate copies share the same camera exposures. The Beta 7 CLI and Rust-backed filter agreed in both input orders. The first group found every shared exposure but also emitted 43 false pairs. The second group had nine false pairs and 43 misses. Includes the generator, recorded maps and a replay command. The fixed regression suite is unchanged.

## December 22, 2026 · Beta 7 native field-order experiment

* The [opt-in research build](benchmark/experiments/beta7/SWAP-NATIVE.md) recovered 229 evaluation pairs in the Rust CLI and FFmpeg in both orders. All 10,675 prior pairs remained, with no wrong or extra pairs in the fixed replay. Four raw edit checks now pass. The equivalent clean H.264 positions were missing, so the safety check remains open. Released builds are unchanged.

## December 22, 2026 · Beta 7 browser timing experiment

* [Reversed fields](benchmark/experiments/beta7/FIELD-ORDER.md) account for 780 unavoidable misses under the two-forward-output rule. A diagnostic found 229 possible additional evaluation pairs after Rust review. Local edits still fooled it, and the stricter check rejected every supported clean proposal. No matching or release change.

* [Tracing 28 edited positions](benchmark/experiments/beta7/IDENTITY.md) separated same-clock recovery from 12 earlier admissions. A local warning located 11 of 18 surviving patch changes but would also discard 165 good pairs on the unmodified encodes. It stays diagnostic.

* [Two adjacent edits](benchmark/experiments/beta7/FLANK.md) reproduced five exact-picture errors across ten new preview comparisons in both native interfaces. [Neighboring patch history](benchmark/experiments/beta7/HISTORY.md) caught large changes but missed small squares. The proposed checks lost clean pairs on new encodes and remain outside the release.

* [Neighboring motion and color checks](benchmark/experiments/beta7/STAGES.md) traced all 26 losses. A trial recovered 11 but accepted 27 altered pictures on a new set of 32 checks in both native tools. It remains outside the matcher. [Reproduce the comparison](benchmark/experiments/beta7/STAGES.md#reproduce).

* [Single-frame interventions](benchmark/experiments/beta7/RIVALS.md#did-the-missing-picture-itself-change) reproduced 26 lost matches at unchanged neighboring frames across 16 trials in both native tools. The proposed retry failed direct edit controls and remains disabled. No change to the engine or release scores.

* [Short gaps](benchmark/experiments/beta7/HOLES.md) tested a bounded clock and field-order check on all 386 existing maps. Picture tests retained only 15 of 677 evaluation proposals. [Changing the gray plane](benchmark/experiments/beta7/PIXELS.md) reproduced the browser difference. Independent changed-picture tests still exposed errors. No matcher or release change.

* [First-pass edit maps](benchmark/experiments/beta7/FIRST.md) checked 38 generated cases in both orders. A wider comparison removed ten ambiguous proposals. Eight wrong proposals survived the temporal check, including three byte-identical deliveries. The matcher and release scores are unchanged.

* [Pending reads and decoded picture checks](benchmark/experiments/beta7/OUTPUT.md) fixed a cancellation stall in the isolated reader. Three desktop engines passed seven retries each, with 90/90 pictures and times per seek. [Independent edit controls](benchmark/experiments/beta7/OUTPUT.md#independent-endpoint-controls) recovered four isolated endpoints per direction, including two with little motion. No release or native score change.

* [Rechecking window boundaries](https://github.com/groovybits/ffmpeg-phalign/blob/bb73d5516e9288893340f9218b80f77234375d50/benchmark/experiments/beta7/BOUNDED.md) recovered 159 and 168 pairs by direction on one generated 59.94 fps example. Three desktop engines and a separate windowed Rust and FFmpeg test reached 1,438/1,438 unique pairs each way. WebKit's short replay warning remains open. Test code only.

* [Cancel and retry a long seek](benchmark/experiments/beta7/README.md#cancel-and-retry-a-seek). All 12 retries across three desktop engines recovered the requested 90 picture numbers and timestamps. The test also checks decoder and frame disposal.

* [Generated fixtures and measurements](https://github.com/groovybits/ffmpeg-phalign/blob/64e9a205e01c3f33632a58834147365d55edc6d1/benchmark/experiments/beta7/README.md) checked 1,680 numbered pictures per browser, including 60000/1001 fps and irregular presentation times. Chrome, WebKit and Firefox each returned every expected picture and time. The browser read the sample tables independently of FFprobe.
* A separate 24 fps edit retained all 47 expected pairs in both directions through the Rust CLI, the Rust-backed filter and each browser test. The released player and fixed native score are unchanged. This experiment supports a narrow range of generated AVC files.

## December 22, 2026 · Beta 6 and same-clock recovery

* [Five-project release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.6) with [FrameAlign](https://github.com/groovybits/framealign/tree/26c4d359c6f228cec0539eafc472d73630e3e8db) and [its FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/2442306b5dff2970d1e633453662194e479d0568). The regional pass checks consecutive picture changes and rejects weak timing evidence.
* The [native replay](https://github.com/groovybits/ffmpeg-phalign/blob/19363470a2092dee390c783d71be6defa2ca12b8/benchmark/experiments/beta6/RESULTS.md) kept 8,884 verified pairs and added 1,791 on the fixed evaluation set. Coverage reached 10,675/18,354 (58.16%). There were no incorrect, extra or lost pairs. [Separate tests](https://github.com/groovybits/ffmpeg-phalign/blob/19363470a2092dee390c783d71be6defa2ca12b8/benchmark/experiments/beta6/README.md) resolved four ticker boundary errors and retain two internal errors. Unknown crops and mattes remain open.
* [VideoBench](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.6/RELEASE.md#what-to-try-in-the-player) now opens on Report, follows elapsed timestamps on slow refreshes and keeps offline commands on the [tools page](https://ensomnia.net/lab/videobench/tools.html).

## December 22, 2026 · Beta 5 and frame-rate changes

* [Five-project release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.5) with [FrameAlign](https://github.com/groovybits/framealign/tree/b261b170b2db47cb1d34d7b62c27ce4df12a5386) and its [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/c01ac501faa3f85bde788491c482490a512263cd). The regional pass uses three timing anchors and a 3×3 grid on the neighboring pictures. It can exclude consistent dark side margins from the grid while keeping whole-picture and color checks.
* [Native replay](https://github.com/groovybits/ffmpeg-phalign/blob/28118a8fb3584fe6400ef49eebe9a4f78ae50709/benchmark/experiments/beta5/RESULTS.md) returned the same pairs in both directions with no wrong or lost pairs. Coverage rose from 8,304 to 8,884 of 18,354 on 210 evaluation cases. The gain includes 398 rate and 182 field pairs. The number of empty cases stayed at 39.
* [Transport checks](https://github.com/groovybits/ffmpeg-phalign/blob/28118a8fb3584fe6400ef49eebe9a4f78ae50709/benchmark/experiments/beta5/TRANSPORT.md), [edited VMAF inputs](https://github.com/groovybits/ffmpeg-phalign/blob/28118a8fb3584fe6400ef49eebe9a4f78ae50709/benchmark/experiments/beta5/EDITED_QUALITY.md) and [broadcast compatibility](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.5/tests/broadcast/BROADCAST.md) are separate controls. [VideoBench](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.5/RELEASE.md#what-to-try-in-the-player) plays and analyzes full local clips by default and supports a shorter interval from each start.

## December 22, 2026 · Beta 4 and the first matches in quiet clips

* [Five-project release](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.4) with [FrameAlign](https://github.com/groovybits/framealign/tree/e87955ed70d0819f07a535cfd66a8c4d354370ef) and its [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/620dba1e631a4a4fcead2bc9ae59ed32ce0c5963). Short, regularly timed clips can use the changes before and after a picture to find a first match. A double-rate comparison also checks both neighboring pictures.
* [Fixed replay and exact maps](https://github.com/groovybits/ffmpeg-phalign/blob/d316034349b1aa662f8d1d824a7a7e11cf614cb9/benchmark/experiments/beta4/RESULTS.md). The Rust CLI and FFmpeg agreed in both directions. They kept all 7,934 correct evaluation pairs and added 370, including 281 on the two quiet sources. No wrong pairs were accepted on this set. Empty cases dropped from 54 to 39. The [separate controls and known ticker limit](https://github.com/groovybits/ffmpeg-phalign/blob/d316034349b1aa662f8d1d824a7a7e11cf614cb9/benchmark/experiments/beta4/README.md) stay outside this score.
* [Audio timing and control cases](https://github.com/groovybits/ffmpeg-phalign/blob/d316034349b1aa662f8d1d824a7a7e11cf614cb9/benchmark/experiments/audio-assist/RECOVERY.md). On a generated 400 ms cut from 30 to 15 fps, comparing motion over equal time intervals with matching sound recovered 24 of 39 pairs, up from three. Silence, replacement sound and one-frame timing errors left the original three unchanged.

## December 22, 2026 · Beta 3 released together, Beta 4 audio check

* [Beta 3](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.3) pins all five projects. The [release checks](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.3/RELEASE.md#verification-scope) distinguish the native benchmark from the browser preview. The 386 comparisons stay fixed.
* In a [separate reproducible experiment](https://github.com/groovybits/ffmpeg-phalign/blob/5adf6f39e53c8add5d981f86f48299aef5ec1b7f/benchmark/experiments/audio-assist/README.md), the native Rust CLI and FFmpeg agreed in both orders. With 200 ms missing from a generated 30 to 15 fps clip, matching sound recovered 27 of 42 pairs, up from six. PCM and AAC added the same 21 correct pairs with no losses or wrong matches. Silence or shifted sound left the six unchanged. At 400 ms the result held at three of 39 in both modes. These controls use synthetic sound.

## December 22, 2026 · Beta 3 field timing and a fixed release benchmark

* The [research core](https://github.com/groovybits/framealign/tree/0b1519f9fc97eedb14cd4bac8c81d3243d07b4e0) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/fcd59b7d6599cf40d7d6af10ae3c49403ee8106f) now withhold isolated matches when alternating motion indicates reversed field timing. The [fixed 386 comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/4efca74b711cc45130741242e21c7509095ba0a7/benchmark/experiments/beta3/FIELDS.md#fixed-benchmark) kept all 16,099 correct v50 pairs and removed all 18 wrong development timestamps. Coverage stayed flat this round.
* Against Beta 2 on the same evaluation frames, coverage rose from 41.17% to 43.23% with 378 more correct pairs and none lost. [Separate controls](https://github.com/groovybits/ffmpeg-phalign/blob/4efca74b711cc45130741242e21c7509095ba0a7/benchmark/experiments/beta3/FIELDS.md#additional-controls) caught six further timing errors. Four earlier ticker errors remain outside the fixed set. [Reproduce the measurements](https://github.com/groovybits/ffmpeg-phalign/blob/4efca74b711cc45130741242e21c7509095ba0a7/benchmark/experiments/beta3/FIELDS.md#reproduction). Beta 2 remains the published suite.

## December 22, 2026 · Beta 3 checking each neighbor separately

* The [v50 research CLI](https://github.com/groovybits/framealign/tree/7b6207230ad2f6dbba203319c4c1b9da3780db54) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/913502fd7bfbdaa9c6b26c3ce926b6ca149d1ac2) test whether a suspected blend still shows up when each neighbor’s contribution is removed separately. The released suite remains Beta 2.
* The [397-case replay](https://github.com/groovybits/ffmpeg-phalign/blob/90c3a7335a5c314655c08e73ec6e6d8185861632/benchmark/experiments/beta3/SIDES.md#fixed-benchmark) kept all 16,882 correct pairs and excluded two additional blends, News 63 and Crew 88. Of the original 83 evaluation blends, 54 are withheld and 29 remain. Precision reached 99.65% at 43.88% coverage.
* [Changing the preceding edit](https://github.com/groovybits/ffmpeg-phalign/blob/90c3a7335a5c314655c08e73ec6e6d8185861632/benchmark/experiments/beta3/SIDES.md#changing-the-previous-frame) exposed a misleading signal at the next clean frame. [Swapping the preceding picture](https://github.com/groovybits/ffmpeg-phalign/blob/90c3a7335a5c314655c08e73ec6e6d8185861632/benchmark/experiments/beta3/SIDES.md#swapping-one-picture) let 41 of 44 missed targets through, but 21 of those trials also admitted other blends. No recovery was enabled. The [32 Crew trials](https://github.com/groovybits/ffmpeg-phalign/blob/90c3a7335a5c314655c08e73ec6e6d8185861632/benchmark/experiments/beta3/SIDES.md#separating-prediction-from-the-edit) found errors even with all-intra encoding at a fixed quantizer.
* [Holding every other decision fixed](benchmark/experiments/beta3/SIDES.md#can-we-restore-just-the-center) would restore 21 clean targets but admit 58 additional one-percent blends. The stricter test with no new errors restored none. This diagnostic leaves both binaries unchanged.

## December 22, 2026 · Beta 3 small areas of motion and distant decisions

* The [v49 research CLI](https://github.com/groovybits/framealign/tree/9d56113c364a1c575b76cca98df92100c98666da) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/1f0607d084d40e1ef8a4e540ddf0f5fc8c01e367) check for agreement across at least three moving tiles within a confirmed blend sequence. The published suite remains Beta 2.
* The [397-case replay](https://github.com/groovybits/ffmpeg-phalign/blob/76c55a6b81d88c19e5a903810bd6508fa4f96cfe/benchmark/experiments/beta3/DISTRIBUTED.md#fixed-benchmark) kept all 16,882 correct pairs and excluded two more News blends. Evaluation precision rose to 99.63% at 43.88% coverage. Of the original 83 blends, 52 are excluded and 31 remain. The News demo sends 96 pairs per order to VMAF, including 11 remaining blends.
* [Both builds](https://github.com/groovybits/ffmpeg-phalign/blob/76c55a6b81d88c19e5a903810bd6508fa4f96cfe/benchmark/experiments/beta3/DISTRIBUTED.md#one-percent-edits) excluded 167 of 176 one-percent edits and still missed the 44 clean controls. Across [26 controlled comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/76c55a6b81d88c19e5a903810bd6508fa4f96cfe/benchmark/experiments/beta3/DISTRIBUTED.md#how-far-a-decision-can-move), changing one decoded picture in a sequence admitted 12 clean pairs and one blend. No recovery rule was enabled. The [support trace](benchmark/experiments/beta3/VOTES.md) identifies one observation shared by 13 windows.

## December 22, 2026 · Beta 3 motion changes and clean neighbors

* The [v48 research CLI](https://github.com/groovybits/framealign/tree/86b720d8fa7951bf92822a0c3466ec6a7ad77565) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/fd151e5296cbf305dd9c88089c7914b246f6c232) use quiet pictures to help locate a recurring blend when movement starts. Every exclusion still needs strong evidence at its own center. Beta 2 remains the published suite.
* The [397-case replay](https://github.com/groovybits/ffmpeg-phalign/blob/265a7bece749295f401cbcc851669cca4579b5dc/benchmark/experiments/beta3/RISING.md#fixed-benchmark) kept all 16,882 correct matches and excluded three more News blends, bringing the total to 50 of 83. Evaluation precision reached 99.60% at 43.88% coverage. The News demo sent 98 pairs to VMAF in either order, including 13 residual blends.
* [Clean neighbors](https://github.com/groovybits/ffmpeg-phalign/blob/265a7bece749295f401cbcc851669cca4579b5dc/benchmark/experiments/beta3/RISING.md#clean-neighbors) remain open. We rejected an override that would have admitted 21 of 50 edited targets. In a [separate encoder test](https://github.com/groovybits/ffmpeg-phalign/blob/265a7bece749295f401cbcc851669cca4579b5dc/benchmark/experiments/beta3/RISING.md#indistinguishable-deliveries), 24 of 44 clean positions had at least one modified alternative with identical H.264 video and presentation times. All 44 still count as misses.

## December 22, 2026 · Beta 3 blend screening at two scales

* The [research CLI](https://github.com/groovybits/framealign/tree/5ece1ac4f97e4f9c6c1a5eaf8075c0f040c4e980) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/2447aed4c76a8f05c8dd993494ca50a412ea6fd2) use a shared 4×4 luma check alongside the original 2×2 observations. Each scale must establish its own recurring pattern. Beta 2 remains the published suite.
* [All 397 comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/aa7b177896a542e5391c573e79666d6b9d907da3/benchmark/experiments/beta3/POOLING.md#fixed-benchmark) retained the same 16,882 correct pairs. Eight more Crew blends stayed out of quality scoring, bringing the total to 47 of 83. Evaluation precision reached 99.57% at 43.88% coverage. The new demo counted 110 VMAF samples in each order, including 14 residual blends.
* [178 additional controls](https://github.com/groovybits/ffmpeg-phalign/blob/aa7b177896a542e5391c573e79666d6b9d907da3/benchmark/experiments/beta3/POOLING.md#additional-controls) showed 75 more correct exclusions without a newly lost match. The [clean neighbor check](https://github.com/groovybits/ffmpeg-phalign/blob/aa7b177896a542e5391c573e79666d6b9d907da3/benchmark/experiments/beta3/POOLING.md#clean-followers) still misses valid frames. Chroma and rounding alone did not reliably distinguish them from 1% blends. The separate Crew deletion test still has two false accepts and two misses.

## December 22, 2026 · Beta 3 moving regions and encoder prediction

* The [research CLI](https://github.com/groovybits/framealign/tree/8c1d0d9d139ffd75bd8d48ee2f9e8c681d6cbf37) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/8974424e8b4e53ef5d4ece0bf34249e2715a6a88) check recurring differences in moving regions and compare temporal smoothing to fine detail. Regional recovery remains opt-in. Beta 2 remains the published suite.
* [Two full 397-case replays](https://github.com/groovybits/ffmpeg-phalign/blob/34898a9965a878dee8a6db72da53b9bfbc4761d9/benchmark/experiments/beta3/TILES.md) kept all 16,882 previously correct pairs. Five additional exclusions on Portrait Active brought the total to 39 of 83 evaluation blends. Precision reached 99.47% at 43.88% coverage. There are 44 accepted evaluation blends left.
* [36 additional AVC comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/34898a9965a878dee8a6db72da53b9bfbc4761d9/benchmark/experiments/beta3/CURVATURE.md) exposed 96 clean matches lost to blend screening. The v46 correction restored 78 without admitting a new blend or losing a v45 match. Eighteen clean pairs remain withheld on a later Mobile encode. The separate 1% Crew test also remains open.
* [Sixteen two-way blend controls](https://github.com/groovybits/ffmpeg-phalign/blob/7afec7fac22776bf0db0c2261bc7451f2f81fab5/benchmark/experiments/beta3/ADJACENT.md) ruled out a proposed shortcut. Restoring the 18 clean neighbors that way would admit 37 blends on the new controls. The matcher keeps its v46 behavior.

## December 22, 2026 · Beta 3 recurring blends

* The [research CLI](https://github.com/groovybits/framealign/tree/7d2dcd727c0362237d8109ee637dafb741f7d10f) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/8abd4867129d5eb4dd49035faff7b292bb5a01d5) now require evidence from the center itself as well as both neighboring frames. A recurring pattern can skip a clean picture without excluding it. Regional recovery remains opt-in.
* [397 comparisons, extra controls and reproduction commands](https://github.com/groovybits/ffmpeg-phalign/blob/732604b6e92579dc9a476f76a5a069853c65aa92/benchmark/experiments/beta3/BLENDS.md) show 34 of 83 evaluation blends and 18 of 97 development blends withheld. All 16,882 previously correct pairs survived. Evaluation precision reached 99.41% at unchanged 43.88% coverage. Irregular edits and the 1% Crew control remain open. Beta 2 remains the published suite.

## December 21, 2026 · Beta 3 gap replay screening

* Both the [research CLI](https://github.com/groovybits/framealign/tree/1b9ac694ad6f02ef1201c748ac8cc676d6d65c30) and [rebuilt FFmpeg filter](https://github.com/groovybits/ffmpeg-phalign/tree/66d6b3ec41240292c7f7e47c0fb8de95077dc088) now exclude an accepted pair when the same movement appears again in an unmatched interval. Across 397 comparisons in both directions, the change removed 50 evaluation repeats and 42 development repeats without losing a good pair or adding any match.
* The [v43 evidence and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/f1fd299a6c3c7ca0e783e7d8ebc3e8d6d0990225/benchmark/experiments/beta3/REPEATS.md) include 24 new edits. The check excluded 104 of 128 repeated matches. All 1,900 correct positions survived. The fixed evaluation retained 8,310 of 18,936 unique positions, with 83 blends still accepted. The [28 additional controls](https://github.com/groovybits/ffmpeg-phalign/blob/df76a0221aedab654fd11ccb3dad77d23f1e9f75/benchmark/experiments/beta3/REPEATS.md#a-new-test-rejects-the-six-vote-rule) showed the proposed blend check would lose 22 good pairs. It remains disabled. Beta 2 stays the published suite.

## December 21, 2026 · Beta 3 replay and timing checks

* The opt-in [Rust timing review](https://github.com/groovybits/framealign/tree/7ee52f6727594f80b23a12f251096c3f4763325b) and [matching FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/tree/ff53a51b8cef78feb4423ba26c4f9b0363eef6be) withheld three one-frame slips in Container AVC. The comparison now yields no pairs. Across all 397 comparisons in both orders, the other coordinates were unchanged from v41.
* The [full replay, measurements and scripts](https://github.com/groovybits/ffmpeg-phalign/blob/a34a9709419b9553ac8041f46b46e9ba9496a240/benchmark/experiments/beta3/README.md) show 8,310 of 18,936 evaluation pairs found, with 83 blends and 50 nonunique repeats still accepted. The 378-pair gain over Beta 2 was already present at v28. Exchanging one decoded picture on Crew narrowed the cause of a separate blend failure. Beta 2 remains the released suite.

## December 21, 2026 · Beta 3 planning and paired controls

* [Six milestones before RC1](https://github.com/groovybits/videobench/blob/main/RELEASE.md#beta-3-to-stable) put scoring safety first. [Beta 2](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.2) remains the current release.
* [Forty-five comparisons on the v41 research pair](https://github.com/groovybits/ffmpeg-phalign/blob/8ee6ca9b1613026c7396b07eb51a5248fbf693cb/benchmark/experiments/brackets/paired/README.md) include eight versions of one Crew window. Changing three earlier pictures switched acceptance of frame 33, whether it was clean or blended. A proposed diagnostic would lose two good pairs on Mobile. The matcher is unchanged.

## December 21, 2026 · Motion compensation above tickers

* The opt-in [Rust matcher](https://github.com/groovybits/framealign/tree/b2a2136c838bfcadbda6071c263409b31dfb4699) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/33834de16a455d82a127c59ea723f2081c3dac7c) follow 16×16 regions to check weak blends. On GOP 10 and 20 deliveries this rejected 9 of 37 errors, preserving all 420 correct pairs. The two persistent Crew blends were rejected under four and one of nine encoder settings respectively. Both still pass on the original GOP 15.
* [Paired evidence, limitations and replay](https://github.com/groovybits/ffmpeg-phalign/blob/515863d7ad1f4e82036d56e591de1840e62ff514/benchmark/experiments/brackets/tracking/README.md) show 78 → 57 incorrect acceptances over 90 encodes with all 2,413 correct coordinates preserved. The original edited challenge still has 12 errors. A separate Foreman test kept 191 correct pairs and all 10 existing errors. The check uses the existing neighbors and costs additional CPU. Beta 2 remains the default.

## December 21, 2026 · Prediction and GOP boundaries above moving tickers

* The opt-in [Rust matcher](https://github.com/groovybits/framealign/tree/5dbcb70493ac5246220dc831799f144e89120154) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/89e104d7274f39ce4cc29f86a0fa8eb935f45a1a) rejected two of eight remaining extra blends. The 36 edited cases kept all 682 correct pairs and 752 misses. Wrong acceptances fell from 14 to 12 including six inherited errors. Beta 2 stays the default.
* [Nine encoding settings and decoded picture exchanges](https://github.com/groovybits/ffmpeg-phalign/blob/a47eee51fa0f4a661578272ef30a8a2ddcdc9aae/benchmark/experiments/brackets/prediction/README.md) separate changes in the suspect picture from changes in its neighbors. The 90 comparisons retained all 2,413 correct observations as wrong acceptances fell from 83 to 78. Two target errors survived all nine settings. Separate GOP 10 and 20 tests still accepted 37 of 48 mixed pictures. All 136 earlier controls and 199 quality comparisons reproduced.

## December 21, 2026 · Rounding and stronger compression

* [Rust](https://github.com/groovybits/framealign/tree/460c6b44b0d239fbbeaebc4dfe7bb8fef883d60f) and the [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/4af50a2dc5f501e4888b2d4e63cd171c89bd9469) retain all 682 correct pairs in 36 ticker stress cases. A rounding check rejects one of nine extra blend errors. Eight remain alongside six inherited errors. Both versions still accepted eight of 16 altered centers in an additional test.
* [Paired replay and limits](https://github.com/groovybits/ffmpeg-phalign/blob/051dcdb7712127b92d5fba98739049f54174aaf0/benchmark/experiments/brackets/guard/README.md) cover 136 earlier ticker controls, 175 cadence comparisons and a compression sweep. Across 32 clean encodes the result rose from 558 to 560 of 1,536 originals. Both gains are the same Akiyo picture at CRF 20 and 23. All 24 direct alterations of that picture were withheld in the CRF 23 test. These checks remain opt-in research. Beta 2 stays the default.

## December 21, 2026 · Recovering the first match on quiet footage

* [Rust](https://github.com/groovybits/framealign/tree/7fe17d9f5de4d72533848f32f4689a4e88ca43dd) and the [paired FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/tree/444380f58b6f3d586db64df99a2ac0832a12fb3b) now check low-motion 4:5 sequences when both experimental passes are enabled. Nine clean encodes of two public titles improved from 109 to 118 of 432 originals. The [175-case comparison](https://github.com/groovybits/ffmpeg-phalign/tree/d1f365aaf7e091af54a4986892485a4f1b1667ee/benchmark/experiments/cadence-repeat/seeds/) found no incorrect or lost pairs. Suggestions remain unscored. Stronger compression still left the opening Akiyo CRF 23 clip without a scored match. Beta 2 defaults stay unchanged.

## December 21, 2026 · One source picture, two deliveries

* [Rust](https://github.com/groovybits/framealign/tree/56032d0f55d0a1dcc35945d7aad9c1332ad9b05a) and the [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/1df1aca82ea2b79b64243b72ae66907bdc01d99e) gained opt-in 4:5 repeat recovery on their research branches. The [two-second target](https://github.com/groovybits/ffmpeg-phalign/tree/77243b61e4371fe8062936e3b3c2295ce765cfe7/benchmark/experiments/cadence-repeat/) improved from 36 to 48 of 48 originals. The 21 generated cases improved from 663 to 730 of 825. Four clean Crew and Akiyo encodes improved from 63 to 64 of 192. No incorrect or lost pairs on these checks. Earlier ticker errors remain open. Defaults and release tags are unchanged.

* [Separating rate conversion and compression](benchmark/experiments/cadence-repeat/#separating-rate-conversion-from-compression) reproduced an Akiyo failure in both builds. Of 48 originals, 38 survived re-encoding at 24 fps, 33 matched after lossless conversion to 30 fps and none matched after lossy conversion to 30 fps. Both tools withheld all uncertain pairs in the last test.

## December 21, 2026 · Weak blends between reliable neighbors

* [New targeted controls](https://github.com/groovybits/ffmpeg-phalign/tree/25199feb7a0b2f957ba50d03ceec331ade3bb68b/benchmark/experiments/brackets/) exposed nine additional false matches from 531 v36 additions. The v33 and v36 maps kept the same 160 earlier correct positions. A diagnostic correction using both neighbors would recover seven clean positions but add eight wrong ones. We left it out. In one isolated case the entire encoded stream was identical after a 1% source blend. The [previous result](https://github.com/groovybits/ffmpeg-phalign/blob/6cc6335a755c68451f2bd62ac3e7525c79409aa5/CHANGELOG.md) covers a different test set. No matcher or release change.

## December 21, 2026 · Matching the program above different tickers

* The [shared Rust matcher](https://github.com/groovybits/framealign/tree/22b1b516103a872769d83b7c5095f06e668775e7) and [FFmpeg integration](https://github.com/groovybits/ffmpeg-phalign/tree/7d1df0898d85b2de97f2e106eacaa2ef9e0f5f8a) recovered 96 of 241 missing program times when the text differed and 27 more when the ticker clock shifted. All 1,112 previous correct times survived. Both input orders agreed with zero wrong matches in [136 ticker comparisons](https://github.com/groovybits/ffmpeg-phalign/tree/31d2458939078f5ac1cce34b8705a0de318274ce/benchmark/experiments/program/). Quality filters still see the graphics. The [earlier record](https://github.com/groovybits/ffmpeg-phalign/blob/379a42672fefb4908cd8d6339462faba6bc6b87d/CHANGELOG.md) remains available. This is opt-in file research ahead of RC1. Beta 2 is unchanged.

## December 21, 2026 · When a ticker keeps scrolling

* The [Rust matcher](https://github.com/groovybits/framealign/tree/c7681b27d58f5b841b46bc97d592c9e5202987de) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/04effcd94cf01e1faeea01a8b1c116f6bbaf7e97) now use program motion above a moving strip to check existing matches. On two titles, the opt-in research build withheld 111 wrong pairs while retaining all 1,112 correct program times. Only 103 of 344 positions matched when text, color, speed and direction differed. [Both input orders, controls and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/tree/abc9766e43d2e2bf9e7846bc3c95518a543ae264/benchmark/experiments/ticker/) separate timing from full-picture fidelity. Beta 2 remains unchanged.

## December 21, 2026 · Checking accepted frames at a deletion

* The [shared Rust check](https://github.com/groovybits/framealign/tree/7aed69bedfb1dadb0d930bfd1f3624b8c7aa4966) and [FFmpeg research build](https://github.com/groovybits/ffmpeg-phalign/tree/8bf4c24b1a9fcfcfa8f4a09f5efbe54fd90455b8) withheld 17 of 20 earlier errors and 3 of 6 in fresh controls. Both preserved all earlier correct positions. [Maps, limits and reproduction commands](benchmark/experiments/locked/) include the downstream PSNR, SSIM and VMAF NEG checks. This work remains opt-in.

## December 21, 2026 · Blends in accepted pairs

* [Paired audit and offline diagnostic](benchmark/experiments/splice/) on 52 Bus and 14 Crew comparisons. Three known Bus errors were already present before regional recovery. The first diagnostic could not evaluate the Crew endpoints. Pooling detail across each picture and checking all three neighbors flagged 20 accepted blends while retaining the 29 correct endpoints tested. This is exploratory. No matcher or release changed.

## December 21, 2026 · Edge softness and deletion boundaries

* [Study and runnable checks](benchmark/experiments/edges/) for the [Rust matcher](https://github.com/groovybits/framealign/tree/1129b93bf69688ea970d2f8f394c049558c925e1) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/3eeac912ebaf5682336e397498dbd1b99cf75cf1). Checking a wider area around edges and separating the three neighbors at a splice recovered five more pairs on NTSC Bus and three on the PAL variant. Both endpoints of the deletion returned. The 36 cut tests retained three pre-existing false matches. These targeted results apply to opt-in research builds. Beta 2 is unchanged.

## December 21, 2026 · Broadcast crop and edge sharpness

* [Results and reproduction](benchmark/experiments/geometry/) for the [shared Rust matcher](https://github.com/groovybits/framealign/tree/724e9519f3a96e37a05c1d349cdfed4f2aeda8bc) and [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/9ce8aa657994e4164c7433cf1e83c36db0ba7105). A common-picture check restored 17 of 30 blocked pairs on Bus at 704×480 and 22 on the 704×576 variant. The 17 targeted comparisons lost no pairs and added no incorrect ones. All 397 benchmark maps stayed unchanged. Opt-in research only. Beta 2 is unchanged.

## December 21, 2026 · Picture normalization and motion review

* [Research results and reproduction](benchmark/experiments/normalize/) for the [shared matcher](https://github.com/groovybits/framealign/tree/844be3054c88c192d7593930e04b31f2d048f723) and [FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/tree/c043a76e26b304135cf944eb980d7fbb48a1428f). On 216 picture-only evaluation comparisons, unique recovery rose from 8,028 to 8,310 of 18,936. Every prior pair remained and all 282 additions were correct. The separate motion regression restored seven clean pictures and kept two mixtures out. Opt-in research only. Beta 2 is unchanged.

## December 21, 2026 · Quiet-scene timing diagnostic

* [Compare seven-picture motion across three zero-distance slips](benchmark/experiments/quiet/README.md). In 44 comparisons, a proposed veto flagged the three incorrect coordinates and no correct ones. The controls also expose seven clean exclusions from the existing regional review. No matcher change.

## December 21, 2026 · Benchmark 1.0

* Publish the [frozen input groups, assembly tools and scoring protocol](benchmark/README.md) and [397-case comparison](benchmark/RESULTS.md) for Beta 2 and regional research. Link [case counts](benchmark/evidence/cases.csv) to the [source inventory](benchmark/sources.json). Keep footage out of Git.
* Add separate [transport](benchmark/transport.py), [HDR and depth](benchmark/conversion.py) and [1080p quality](benchmark/quality.py) checks. Pin libvmaf 3.2.1 and explicit models in a [Docker and Podman build](benchmark/Dockerfile). No change to released binaries or tags.

**December 20, 2026.** This project patches a local build of FFmpeg 9.0.1. Choose the path that fits the comparison.

| Path | How it works | Important limit |
| --- | --- | --- |
| [Native `phalign`](https://github.com/groovybits/ffmpeg-phalign/tree/v0.1.0-alpha.2) | Compares a short queue of decoded pictures. Two outputs feed quality filters directly. | The search window defaults to 8 frames and ranges from 1 to 32. Long interruptions can defeat it. |
| [Two-pass helper](https://github.com/groovybits/ffmpeg-phalign/blob/6fd40518c0208403f50d04fd8a8efe4ce74f7ff0/compare.py) | The FrameAlign CLI creates a map. FFmpeg reads the files again and scores accepted pairs. | Requires seekable files. The helper accepts up to 512 contiguous runs per side. |
| [Experimental `framealign`](https://github.com/groovybits/ffmpeg-phalign/blob/88b55af576725161e899a1862fdd13e76a4a2f57/BRIDGE.md) | FFmpeg calls the standalone matcher’s Rust core in process and passes the original matched pictures downstream. | Both inputs must end before output starts. The cap is 2,048 frames per input and 268,435,456 pixels combined. |

The two filters produce an analysis timeline. Use each input’s original timestamps to interpret edits and cadence. The output clock counts accepted pairs and does not preserve audio sync. Native PHAlign buffers the current frame, the selected window and two confirmation frames per input. It stops after processing buffered frames at the end of the shorter input. An unread tail stays outside the map.

## December 21, 2026 · Multiple motion tracks and skipped source exposures

[Reproduction instructions, coordinate changes and remaining errors](https://github.com/groovybits/ffmpeg-phalign/blob/27f1cfb7a2287a58df4ec55cd24cd4199ebaaff2/crate-test/MULTI.md) · [Codec and GOP recipes](https://github.com/groovybits/ffmpeg-phalign/blob/27f1cfb7a2287a58df4ec55cd24cd4199ebaaff2/crate-test/RENDITIONS.md)

The optional Rust matcher in FFmpeg framealign and avalign now follows independent moving regions using relative timestamps. On 24 development comparisons it withheld 103 additional blended pairs and kept all 1,321 correct audio-assisted matches. On 32 new comparisons it withheld 17 more blends, all in a single scene, while keeping 1,548 correct matches. A retained picture can still be a blend. This research build requires relinking the FFmpeg adapter. The released filters are unchanged.

## December 21, 2026 · Review of initial frame matches

[Results, limitations and runnable comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/2d1d6e8a656b374f64ef8e2ee206af08a03514cb/crate-test/INITIAL.md). The optional Rust regional pass and the linked framealign and avalign filters now check earlier matches for partial exposures using local motion. They withheld 38 of 209 ineligible initial pairs on 16 development comparisons and four of 648 on 24 new comparisons. The final build retained every correct match observed in these runs and the single-picture restorations. On the 16 comparisons, assisted precision went from 71.55% to 75.17% with coverage unchanged. Look for `initial_withheld` in the graph log and `regional_motion` in the CLI mixture report. The installed suite remains Beta 2.

## December 21, 2026 · Tracking motion around retained neighbors

[Results and runnable checks](https://github.com/groovybits/ffmpeg-phalign/blob/bfae9e4cb46e307bfcb139f7fbb3f9f2842233b7/crate-test/RETAINED.md) for the experimental Rust CLI and linked FFmpeg filters. Regional recovery now checks local color motion across seven pictures. Assisted mode withheld six of seven targeted blends while keeping all 80 correct additions in the 16 cadence comparisons. It withheld four more modified additions on 28 mixed-cadence cases. Coverage on the earlier fixed set stayed at 1,661 of 1,888 eligible pairs. The CLI also preserves fractional start offsets on its internal regional decode pipe. This research remains opt-in for bounded files. Released binaries are unchanged.

## December 21, 2026 · Skipped pictures near a splice

[The generated comparison and commands](https://github.com/groovybits/ffmpeg-phalign/blob/dd9a329827ffa826f655f3d0171b104c4a1333f6/crate-test/SKIPPED.md) distinguish five blends involving skipped pictures from seven involving retained neighbors. A temporal warning separated one of the twelve modified additions, but also flagged ten clean positions when tested across the full authored paths of 20 new comparisons. The probe leaves the matcher unchanged.

## December 21, 2026 · Cadence recovery and partial blends

[Cadence results and commands](https://github.com/groovybits/ffmpeg-phalign/blob/328db492bc5449a6b9d03c755f1e0b125cb5d8e6/crate-test/CADENCE-RC.md) · [Single-picture controls and diagnostic](https://github.com/groovybits/ffmpeg-phalign/blob/3928a8e94405b3937ea34ff1a62eca919362e4be/crate-test/LOCAL-MIX.md)

Assisted recovery in the opt-in Rust and FFmpeg research builds regained 27 of 37 targeted pairs. The independent cadence comparison still exposed 21 modified additions and one ambiguous occurrence. Changing only the target picture produced a decoded difference in all 21 restoration tests. No tested scalar threshold on the strongest regional projection could reject a modified addition while keeping every correct control. The diagnostic leaves the matcher unchanged.

## December 21, 2026 · Testing replay warnings

[Results and commands](https://github.com/groovybits/ffmpeg-phalign/blob/fb43d3b21d7de5edb49e880e4ea4ec7396cae5e2/crate-test/ACTIVITY-REPLAY.md) · [Rust activity test](crate-test/activity_replay.rs) · [New fixtures](crate-test/activity_cases.py)

The earlier six-picture pixel test flagged all 11 ambiguous additions in the Beta 1 study and 17 more on new comparisons. It would preserve all 144 and 69 correct additions respectively. Regional activity also found the repeats, but flagged 24 valid additions from similar takes. The released map still has unresolved repeats. This diagnostic leaves both filters, the CLI and quality scores unchanged.

## December 21, 2026 · Conditional recovery and sound evaluation

**[Ensomnia Labs Beta 1](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.1)** · [Native build and commands](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.1/RELEASE.md#recover-pairs-in-completed-files) · [Frozen A/V research](https://github.com/groovybits/ffmpeg-phalign/blob/ff44b10ac50e455a1063efc868adc112aa92d015/crate-test/BETA-AV.md)

The alpha.6 adapters expose `file_recovery=1` on `framealign` and `avalign` for two completed files. Native `phalign` retains its existing search. [This project’s release sources](https://github.com/groovybits/ffmpeg-phalign/tree/suite-v0.2.0-beta.1) are pinned separately from the main baseline and the published crates. Leave file recovery off on live inputs.

The new option starts locally, retries eligible gaps on the prepared descriptors and preserves every existing pair and distance. On 30 targeted comparisons it recovered all 3,204 eligible pairs with no extra pairs. The earlier unconditional sequence search found 3,192 and returned 83 extras. On the separate 24-case compressed evaluation, both recovered 1,527 of 1,888 eligible pairs and both still accepted 17 altered and 12 ambiguous frames. Sound recovered 21 additional proposals over the picture-only experiment. Those research proposals stay outside the quality metrics.

## December 21, 2026 · File recovery after an uncovered interval

[Results and limits](https://github.com/groovybits/ffmpeg-phalign/blob/89a513e8302982abf756676dc8e8fcdce9559993/crate-test/GAP-POLICY.md) · [Run the test](https://github.com/groovybits/ffmpeg-phalign/blob/89a513e8302982abf756676dc8e8fcdce9559993/crate-test/GAP-POLICY.md#reproduce) · [Routing experiment](https://github.com/groovybits/ffmpeg-phalign/blob/89a513e8302982abf756676dc8e8fcdce9559993/crate-test/gap_policy.py)

On nine generated comparisons the experimental policy proposed 957 of 960 eligible pairs, up from 581 with local tracking. Six comparisons triggered the relock pass. Three trailing pictures remained unresolved. The live and nonseekable bypasses are decision tests only. The installed programs are unchanged.

## December 21, 2026 · Restoring a single frame

[Results](https://github.com/groovybits/ffmpeg-phalign/blob/146fbd0995d0e701263f8e25c95a6e6f42a1ee83/crate-test/RESTORE.md) · [Run the controls](https://github.com/groovybits/ffmpeg-phalign/blob/146fbd0995d0e701263f8e25c95a6e6f42a1ee83/crate-test/RESTORE.md#reproduce) · [Generated color chart](https://github.com/groovybits/ffmpeg-phalign/blob/146fbd0995d0e701263f8e25c95a6e6f42a1ee83/crate-test/restore_inputs.py)

Restoring only the center frame cleared three of the four faint-blend alerts. One persisted on a correct released pair. In eight of 97 trials the entire decoded video remained identical. Another 22 showed a difference only in color within the five-picture window. The existing diagnostic missed all 64 edited centers on the fresh chart. No change to scoring or the installed programs.

## December 21, 2026 · Weak blends and compression

[Evidence and limits](https://github.com/groovybits/ffmpeg-phalign/blob/04e72def210b65b0f5606f8fc2000ff6fedf55ca/crate-test/BLENDS.md) · [Run the experiment](https://github.com/groovybits/ffmpeg-phalign/blob/04e72def210b65b0f5606f8fc2000ff6fedf55ca/crate-test/BLENDS.md#reproduce-the-checks) · [Rust neighborhood probe](https://github.com/groovybits/ffmpeg-phalign/blob/04e72def210b65b0f5606f8fc2000ff6fedf55ca/crate-test/blend_triplet.rs) · [Motion grid](https://github.com/groovybits/ffmpeg-phalign/blob/04e72def210b65b0f5606f8fc2000ff6fedf55ca/crate-test/blend_grid.py)

Checked five decoded pictures per input with moving 3 × 3 patches and a nine-region motion check. On the 77 modified proposals from the replay study, 52 flags had supporting evidence, including two of 14 faint blends. Two additional alerts landed outside the edited area.

Across 170 generated comparisons the final diagnostic flagged zero of 2,012 correct proposals and zero of 9,032 testable correct released matches. It identified only four of 97 proposals containing a 5% blend. We left the released programs, frame maps and quality scoring unchanged.

## December 21, 2026 · Replays and second takes

[Results and limitations](https://github.com/groovybits/ffmpeg-phalign/blob/a5476f64d6c6c7a4b9a2839a28240beee4b56ff6/crate-test/REPEATS.md) · [Reproduce the checks](https://github.com/groovybits/ffmpeg-phalign/blob/a5476f64d6c6c7a4b9a2839a28240beee4b56ff6/crate-test/REPEATS.md#reproduce-the-checks) · [Rust scan](https://github.com/groovybits/ffmpeg-phalign/blob/a5476f64d6c6c7a4b9a2839a28240beee4b56ff6/crate-test/repeat_scan.rs) · [Local difference test](https://github.com/groovybits/ffmpeg-phalign/blob/a5476f64d6c6c7a4b9a2839a28240beee4b56ff6/crate-test/repeat_patch.rs)

Corrected the occurrence labels in the earlier replay test. Ten of 62 ambiguous proposals pointed to the inserted copy. The unique-picture totals are unchanged.

On 14 fresh generated comparisons the experimental search and review increased unique coverage from 1,048 to 1,158 of 1,380 eligible pairs. It excluded all 64 ambiguous additions and withheld 11 correct additions. Other controls still admitted modified pictures. These tests leave the released Rust and FFmpeg maps and quality scores unchanged.

## December 21, 2026 · Checking both color channels during a pan

[Generate the comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/48ec64cec26b9a4435f90b75e420d0d61ac7286c/crate-test/plane_check.py) · [Verify the results](https://github.com/groovybits/ffmpeg-phalign/blob/48ec64cec26b9a4435f90b75e420d0d61ac7286c/crate-test/plane_report.py) · [Measurements and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/48ec64cec26b9a4435f90b75e420d0d61ac7286c/crate-test/README.md#testing-both-chroma-planes-during-a-pan)

Across 20 comparisons of two new generated scenes, checking both chroma channels reduced false alarms from 48 to 26 among 1,560 clean frames with neighbors. It also localized fewer edits, down from 57 to 52 of the 149 marked pictures that differed from a clean encode. The test remains separate from the matcher and quality scores.

## December 21, 2026 · Tracking color changes on a moving background

[Rust detector](https://github.com/groovybits/ffmpeg-phalign/blob/f1410ca749d9d8390a1b2d7408ba79cff8aa6fec/crate-test/pan_patch.rs) · [Generate the comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/f1410ca749d9d8390a1b2d7408ba79cff8aa6fec/crate-test/pan_check.py) · [Check the counts](https://github.com/groovybits/ffmpeg-phalign/blob/f1410ca749d9d8390a1b2d7408ba79cff8aa6fec/crate-test/pan_report.py) · [Results and limits](https://github.com/groovybits/ffmpeg-phalign/blob/f1410ca749d9d8390a1b2d7408ba79cff8aa6fec/crate-test/README.md#following-a-color-patch-through-a-pan)

On the first generated pan, tracking background motion localized 12 of 40 one-frame edits with no false flags in 476 unmodified centers. The previous thumbnail test localized three. On a fresh reverse pan the motion check localized 14 of 40 and flagged eight unmodified centers. Those eight would cost correct pairs, so the rule stays outside scoring.

## December 21, 2026 · Which color changes survive encoding?

[Run the generated comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/6cb5a5a3865b6623a8a30ec6a0fcd5f2d7d6c1e3/crate-test/triplet_check.py) · [Rust detector](https://github.com/groovybits/ffmpeg-phalign/blob/6cb5a5a3865b6623a8a30ec6a0fcd5f2d7d6c1e3/crate-test/chroma_triplet.rs) · [Results and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/6cb5a5a3865b6623a8a30ec6a0fcd5f2d7d6c1e3/crate-test/README.md#can-a-one-frame-color-change-disappear-during-encoding) · [Check the counts](https://github.com/groovybits/ffmpeg-phalign/blob/6cb5a5a3865b6623a8a30ec6a0fcd5f2d7d6c1e3/crate-test/triplet_report.py)

Of 36 isolated edits on a generated scene, 17 produced byte-identical H.264 video streams to their clean controls. Adding a four-sample color check localized 10 of the 19 surviving edits with the shipped Rust map, up from six. With known timing it localized 17, up from 12. It added one false flag on an earlier test and found little on a new panning scene. The experiment leaves both matchers and scores unchanged.

## December 21, 2026 · Separating brief color changes from compression residue

[Generate the pulse cases](https://github.com/groovybits/ffmpeg-phalign/blob/0fa7168209ced8dceac03d2bff66dd05264cc0e1/crate-test/pulse_hints.py) · [Check the results](https://github.com/groovybits/ffmpeg-phalign/blob/0fa7168209ced8dceac03d2bff66dd05264cc0e1/crate-test/pulse_report.py) · [Measurements and limits](https://github.com/groovybits/ffmpeg-phalign/blob/0fa7168209ced8dceac03d2bff66dd05264cc0e1/crate-test/README.md#distinguishing-a-color-pulse-from-compression-residue)

On eight new comparisons at known positions, a temporal peak check detected 104/104 strong color pulses and flagged 8/616 unmodified pictures. Counting neighboring changes detected 25/104 with 82 false flags. The peak check missed all 52 weak pulses in four other comparisons. On actual proposals across all 20 new cases, it lost six correct pairs and left twelve modifications. The experiment stays outside both scoring paths.

## December 21, 2026 · Testing small color changes across neighboring pictures

[Run the generated comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/195137d3a9a75f7516f2da3e2ad9a88c6f055c44/crate-test/chroma_hints.py) · [Measurements and limitations](https://github.com/groovybits/ffmpeg-phalign/blob/195137d3a9a75f7516f2da3e2ad9a88c6f055c44/crate-test/README.md#can-nearby-color-changes-identify-a-small-overlay)

A temporal check flagged 32 of 40 moving color marks while retaining all 744 correct additions across the earlier controls. On 20 held-out comparisons it flagged 79 of 92 modified proposals and lost one of 56 correct additions. Weak marks and short pulses remain difficult. The experiment leaves both matchers and quality scores unchanged.

## December 21, 2026 · What the scene report can tell us about possible breaks

[Run three generated cases](https://github.com/groovybits/ffmpeg-phalign/blob/23586a3cfdd272e9ae98c240f732f3e75cbc4794/crate-test/break_sections.py) · [Results and commercial break research roadmap](https://github.com/groovybits/ffmpeg-phalign/blob/23586a3cfdd272e9ae98c240f732f3e75cbc4794/crate-test/README.md#what-can-we-see-at-a-possible-commercial-break)

The CLI marked a one-sided insert as extra. A same-length replacement produced unlinked shots on both sides. A shared insert matched normally. The Rust-backed FFmpeg filter agreed with the CLI on the shot annotations and matched pairs in both input orders. These tests exercise alignment. Commercial classification remains a research goal.

## December 21, 2026 · Keeping both correct pictures when the sound cut is late

[Run the experiment](https://github.com/groovybits/ffmpeg-phalign/blob/c9481825371d4d380d653bd1c9c04cdb00ccdc7a/crate-test/dual_hints.py) · [Counts, method and limits](https://github.com/groovybits/ffmpeg-phalign/blob/c9481825371d4d380d653bd1c9c04cdb00ccdc7a/crate-test/README.md#protecting-visual-matches-when-sound-edits-arrive-late)

Preserving the first visual match recovered both losses at the same edit across two compression settings. The experimental total rose from 1,429 to 1,512 of 1,866 eligible pairs. A second visual candidate did as well as an audio hint. In 22 new challenges the second choice added 25 unique pairs and 16 modified pictures. These proposals remain outside the shared Rust matcher and all quality scores. The CLI and Rust-backed FFmpeg maps agreed in both input orders.

## December 21, 2026 · Local motion and audio on compressed clips

[Run the experiment](https://github.com/groovybits/ffmpeg-phalign/blob/406923da123cdf83fdc5485ceaaa6ebdb23b7bfc/crate-test/compressed_hints.py) · [Counts and method](https://github.com/groovybits/ffmpeg-phalign/blob/406923da123cdf83fdc5485ceaaa6ebdb23b7bfc/crate-test/README.md#compressed-picture-recovery-with-one-proposal-per-position)

In the held-back diagonal motion test the Rust map had 1,043 of 1,866 eligible pairs. Independent motion checks found 371 additional video candidates. Allowing audio to redirect the search only with support at both ends gained 17 and lost two relative to video-only recovery. There were zero wrong additions on these generated cases. Both losses followed a late audio edit. The published matcher is unchanged.

## December 21, 2026 · Checking acoustic hints against known picture edits

[Method and counts](https://github.com/groovybits/ffmpeg-phalign/blob/087edd957d3e668007861a0616b4de3c3f27a4c8/crate-test/README.md#can-common-sound-locate-a-missed-picture) · [Generated test](https://github.com/groovybits/ffmpeg-phalign/blob/087edd957d3e668007861a0616b4de3c3f27a4c8/crate-test/sound_hints.py) · [Previous changelog](https://github.com/groovybits/ffmpeg-phalign/commit/6a94b87e95f0fbf6b5585218a304c83343ef8624)

Acoustic hints plus video hints located 124 missed positions after independent picture checks, up from 104 with video hints alone. Audio proposed 49 incorrect offsets across the nine lossless controls. Full-picture lookup alone found all 191 misses. This experiment leaves the published scoring path unchanged.

## December 21, 2026 · Both audio-enabled crates are available

[FrameAlign 0.3.0-alpha.9-bridge.12](https://crates.io/crates/framealign/0.3.0-alpha.9-bridge.12) · [FFmpeg PHAlign 0.1.0-alpha.5](https://crates.io/crates/ffmpeg-phalign/0.1.0-alpha.5) · [CLI sources](https://github.com/groovybits/framealign/blob/7d5d48b832463943b547c349255408aec2ddcd09/CRATE.md) · [Filter sources](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/CRATE.md) · [Previous changelog](https://github.com/groovybits/ffmpeg-phalign/commit/8ab7f9fa82d900ae5e99c7f24022d018b560dd21)

Both registry checksums matched the verified packages. A fresh Cargo install and a separate Rust consumer recovered all 119 pairs of the generated edit in both orders. Native PHAlign and the Rust adapter passed all 12 combinations of filter, metric and direction. [Audio checks](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/test_audioalign.py) also passed with the registry CLI. Cargo leaves FFmpeg unchanged. Build the patched executable separately for the filters.

## December 20, 2026 · Bridge.12 adds optional audio alignment and relative A/V timing

[CLI and repeat research](https://github.com/groovybits/framealign/blob/43bd22f5d0003c923c0f7919eaceef6b473cfd98/AUDIO.md) · [FFmpeg graphs](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/AUDIO.md) · [Fingerprint matching](https://github.com/groovybits/framealign/blob/43bd22f5d0003c923c0f7919eaceef6b473cfd98/fingerprints.rs) · [Generated audio tests](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/test_audioalign.py) · [Fresh blend controls](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/test_phase_motion.py) · [Previous changelog](https://github.com/groovybits/ffmpeg-phalign/commit/167ee95ae1e4fd4e7ff2682750a27df2c1e97bc1)

The research builds add `audioalign` and `avalign`. Timing uses at most 12 seconds of mono audio. Six AAC delays and 32 PCM delays were recovered in both directions. After a 200 ms deletion, acoustic anchors located the two offsets and the constant-delay check withheld its result. Picture scoring remains independent. [Additional motion tests](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/NEIGHBOR-PHASE.md#follow-up-on-other-motion) exposed a limitation of the offline blend warning. It missed all 59 modified pictures admitted on those fixtures. The initial crates.io releases are unchanged.

## December 20, 2026 · Checking where a half-rate blend ends

[Study and instructions](https://github.com/groovybits/ffmpeg-phalign/blob/4ba7b14c503e8a83dd1d5c4ebdbdb2be5018da22/NEIGHBOR-PHASE.md) · [Rust probe](https://github.com/groovybits/framealign/blob/3aa4dcce401bdff5cda999c20793aca1d8ae1190/neighbor_phase.rs) · [Generated comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/4ba7b14c503e8a83dd1d5c4ebdbdb2be5018da22/test_neighbor_phase.py) · [Measurements](https://github.com/groovybits/ffmpeg-phalign/blob/4ba7b14c503e8a83dd1d5c4ebdbdb2be5018da22/neighbor-phase.json) · [Independent recount](https://github.com/groovybits/ffmpeg-phalign/blob/4ba7b14c503e8a83dd1d5c4ebdbdb2be5018da22/verify_neighbor_phase.py) · [Previous changelog](https://github.com/groovybits/ffmpeg-phalign/commit/dc5ef11213e9c6aab5ee9617412e2e05a1fdbb61)

In two H.264 examples, warnings persisted for two pictures after an edit ended. Requiring five consecutive scored positions to agree flagged 27 of 62 modified pictures and zero correct ones across 60 generated comparisons. Related panning patterns account for 26 of those 27 findings. The check stays offline. The CLI, FFmpeg filters and quality maps are unchanged.

## December 20, 2026 · Bridge.11 traces uncertain offsets and half-rate sampling

[Methods and limits](https://github.com/groovybits/ffmpeg-phalign/blob/61420b888de96949eed6630612c0d2abe6bf672c/GAP-TRACE.md) · [Rust search](https://github.com/groovybits/framealign/blob/bd35e5d2eec6192c0db0a70baea6222651fa839d/trace.rs) · [Build the pair](https://github.com/groovybits/ffmpeg-phalign/blob/61420b888de96949eed6630612c0d2abe6bf672c/BRIDGE.md#reproduce-the-build) · [Video checks](https://github.com/groovybits/ffmpeg-phalign/blob/61420b888de96949eed6630612c0d2abe6bf672c/test_gap_trace.py) · [Maps](https://github.com/groovybits/ffmpeg-phalign/blob/61420b888de96949eed6630612c0d2abe6bf672c/gap-trace.json) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/61420b888de96949eed6630612c0d2abe6bf672c/verify_gap_trace.py) · [VMAF isolation test](https://github.com/groovybits/ffmpeg-phalign/blob/61420b888de96949eed6630612c0d2abe6bf672c/test_trace_vmaf.py) · [Previous changelog](https://github.com/groovybits/ffmpeg-phalign/commit/ef36e9d0e1becdaee24ea42c062a1c904009e016)

The research CLI adds `--trace-gaps` and the Rust-backed filter adds `trace_gaps=1`. Both leave the scored map unchanged. Twelve clean half-rate conversions produced 216 additional correct timing suggestions. Eight conversions with weak blends produced 34 suggestions on altered pictures. The 86 generated tests include both input orders, scene changes, holds and replays. In a separate check after a 112-frame insertion, all 42 hints stayed outside the seven scored pairs and every VMAF sample stayed identical. Native PHAlign and the published Cargo packages are unchanged.

## December 20, 2026 · Finding weak edits outside the strongest motion tile

[Study and instructions](https://github.com/groovybits/ffmpeg-phalign/blob/81a3c716a89dfc7656cfa6d34cfca7096b96b1e9/PATCH-MOTION.md) · [Rust probe](https://github.com/groovybits/framealign/blob/f2910342c93cb26876c1af2abe65c03f09bee9c4/patch_motion.rs) · [Video test](https://github.com/groovybits/ffmpeg-phalign/blob/81a3c716a89dfc7656cfa6d34cfca7096b96b1e9/test_patch_motion.py) · [Generated results](https://github.com/groovybits/ffmpeg-phalign/blob/81a3c716a89dfc7656cfa6d34cfca7096b96b1e9/patch-motion.json) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/81a3c716a89dfc7656cfa6d34cfca7096b96b1e9/verify_patch_motion.py) · [Sample locations](https://github.com/groovybits/ffmpeg-phalign/blob/81a3c716a89dfc7656cfa6d34cfca7096b96b1e9/patch_coverage.py) · [Previous release notes](https://github.com/groovybits/ffmpeg-phalign/commit/50e228bf21d49f929246ccc3d41acdab35f57f98)

In one compressed pointer test the 32 × 32 grid hid all 32 changed samples. At a different quality the 128 × 72 grid retained 34 changed samples, all outside the strongest tile. Seven correct gap proposals across 30 comparisons came from a single repeated shuttle position. The same rule passed ten wrong comparisons in a separate slow-motion test. This offline experiment leaves the CLI, both FFmpeg filters and released packages unchanged.

## December 20, 2026 · Aligning video before VMAF

[Release with video and inputs](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.3) · [FFmpeg commands](https://github.com/groovybits/ffmpeg-phalign/blob/d27498a12d40538e8653872e1af95dcb637e0ba8/VMAF-DEMO.md) · [Run the test](https://github.com/groovybits/ffmpeg-phalign/blob/d27498a12d40538e8653872e1af95dcb637e0ba8/vmaf_demo.py) · [Frame map](https://github.com/groovybits/ffmpeg-phalign/blob/d27498a12d40538e8653872e1af95dcb637e0ba8/vmaf-frames.csv) · [Scores](https://github.com/groovybits/ffmpeg-phalign/blob/d27498a12d40538e8653872e1af95dcb637e0ba8/vmaf-summary.json)

Christi Kennedy at Ensomnia Labs published [framealign 0.3.0-alpha.9-bridge.10](https://crates.io/crates/framealign/0.3.0-alpha.9-bridge.10) and [ffmpeg-phalign 0.1.0-alpha.2](https://crates.io/crates/ffmpeg-phalign/0.1.0-alpha.2). A fresh registry consumer matched the standalone CLI and the Rust filter on the 119-pair test. All 12 graph runs passed, including native PHAlign and both input orders.

The PHAlign 0.1.0-alpha.3 source preview adds a second, six-second test with a cut, eight missing pictures and two black inserts of four pictures each. Both filters found 136/136 shared pictures, with zero wrong pairs in both orders. Mean VMAF was 42.33 on all 144 timestamp pairs, 44.80 on the 136 surviving delivery frames by timestamp and 98.12 on those same pictures after alignment. Every aligned score agreed with the independent edit list. This release changes the demonstration and verification, leaving the matching rules unchanged.

## December 20, 2026 · Preliminary Rust packages

[ffmpeg-phalign 0.1.0-alpha.2](https://github.com/groovybits/ffmpeg-phalign/blob/ef7ade0374f5eaa40db005c3d20a4abaebd1a085/CRATE.md) packages Rust filter graphs, a pair parser, C sources and registration patches for FFmpeg 9.0.1. Use a patched FFmpeg for the filters. [FrameAlign 0.3.0-alpha.9-bridge.10](https://github.com/groovybits/framealign/blob/f10a966443c61954730ba9eaac0fd1299277be08/CRATE.md) contains the matcher and CLI.

[Run the package comparison](https://github.com/groovybits/ffmpeg-phalign/tree/main/crate-test). On one generated edit the CLI, Rust library and both filters recovered all 119 shared pictures in either input order. Both filters preserved the original timestamps in their pair logs across all 12 SSIM, PSNR and VMAF runs. The matching rules are unchanged.

## December 20, 2026 · Measuring blended frames and repeated brightness

[Generated comparisons and commands](https://github.com/groovybits/ffmpeg-phalign/blob/677ea58acb6068491419aa83124c48af045d7cce/BLEND-METRICS.md) · [Rust diagnostic](https://github.com/groovybits/framealign/blob/b5b31b7db8786d3609ee67b77a1dd3e0415867d7/repeated_detail.rs)

FrameAlign and its FFmpeg filter matched all 48 original positions and skipped 48 inserted blends in a 24 to 48 fps test. The same inserted pictures scored 37.40 dB PSNR against the intended blend and 16.63 dB against withheld motion. In 54 separate color tests, the final experimental screen kept 518 correct pairs and 12 blends, all on lossless inputs. No proposals entered the matcher or quality scores.

## December 20, 2026 · Testing recovery between two matched frames

[Results and commands](https://github.com/groovybits/ffmpeg-phalign/blob/72b659f197a0a3472308fe9db7de09b4e0251625/GAP-ORDERS.md) · [Gap test](https://github.com/groovybits/ffmpeg-phalign/blob/72b659f197a0a3472308fe9db7de09b4e0251625/test_gap_orders.py) · [Video comparison](https://github.com/groovybits/ffmpeg-phalign/blob/72b659f197a0a3472308fe9db7de09b4e0251625/test_gap_visibility.py) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/72b659f197a0a3472308fe9db7de09b4e0251625/verify_gap_orders.py)

Across 226 generated comparisons, requiring a complete run to pass the timing, color and motion checks left one correct and one wrong proposal. A separate one-frame 5% blend and its clean control produced identical H.264 video at CRF 28 in one case. The lossless encode preserved the change. All proposals remain outside scoring. Bridge.10 is unchanged.

## December 20, 2026 · Screening color timing conflicts in bridge.10

[Source tag](https://github.com/groovybits/framealign/tree/v0.3.0-alpha.9-bridge.10) · [Rust check](https://github.com/groovybits/framealign/blob/b69a9d5f463921c512003643d6dd0f3ef166b40c/chroma.rs) · [Paired FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/88b55af576725161e899a1862fdd13e76a4a2f57/BRIDGE.md) · [Study and test commands](https://github.com/groovybits/ffmpeg-phalign/blob/88b55af576725161e899a1862fdd13e76a4a2f57/CHROMA-GUARD.md) · [Generated maps](https://github.com/groovybits/ffmpeg-phalign/blob/88b55af576725161e899a1862fdd13e76a4a2f57/chroma-guard.json) · [Independent recount](https://github.com/groovybits/ffmpeg-phalign/blob/88b55af576725161e899a1862fdd13e76a4a2f57/verify_chroma_guard.py)

Enable `--guard-chroma` or `guard_chroma=1` to withhold persistent color timing conflicts before scoring. Across the previous 168 comparisons the check removed 471 of 3,024 wrong pairs, including 231 of 253 when a single color plane moved. Another 30 compressed comparisons covered moving graphics and spatial offsets. Across all 198, wrong pairs fell from 3,408 to 2,577, retaining all 3,707 correct pairs and 78 ambiguous copies. Both settings missed 3,137 of 6,844 eligible pairs. All changes came from 14 opposite-tick cases. Both input orders and both Rust paths agreed. Native PHAlign and the default settings are unchanged.

## December 20, 2026 · Checking color motion independently of brightness

[Study and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/e0005e706e9bdb49bdd5c361481d5164d4a293be/CHROMA-MOTION.md) · [Rust diagnostic](https://github.com/groovybits/framealign/blob/52783355dc7aedee23a2734f37d8cbb44c342a91/chroma_probe.rs) · [Generator](https://github.com/groovybits/ffmpeg-phalign/blob/e0005e706e9bdb49bdd5c361481d5164d4a293be/test_chroma_motion.py) · [Votes and maps](https://github.com/groovybits/ffmpeg-phalign/blob/e0005e706e9bdb49bdd5c361481d5164d4a293be/chroma-motion.json) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/e0005e706e9bdb49bdd5c361481d5164d4a293be/verify_chroma_motion.py)

The shared CLI and Rust-backed filter agreed on 168 generated comparisons in both orders. The color timing check flagged 248 of 3,024 wrong pairs and no correct ones. It was effective on two-plane opposite ticks and missed every blend. Both filters and defaults remain unchanged.

## December 20, 2026 · Combining whole frames, regions and YUV differences

[Study and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/0b504e6e889093eed9f0797b8b59fafce6bc93af/REGION-FUSION.md) · [Rust diagnostic](https://github.com/groovybits/framealign/blob/4d8515864ef739c074c7f9066bf50973ac3336e2/region_probe.rs) · [Generator](https://github.com/groovybits/ffmpeg-phalign/blob/0b504e6e889093eed9f0797b8b59fafce6bc93af/test_region_fusion.py) · [Votes and maps](https://github.com/groovybits/ffmpeg-phalign/blob/0b504e6e889093eed9f0797b8b59fafce6bc93af/region-fusion.json) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/0b504e6e889093eed9f0797b8b59fafce6bc93af/verify_region_fusion.py)

The standalone and Rust-backed FFmpeg maps agreed in both directions on 118 comparisons. A moving graphic with constant luma revealed when color can distinguish consecutive pictures. On other scenes adding color also introduced more errors. No filter or default changes.

## December 20, 2026 · Testing regional fingerprints on ambiguous frames

[Study and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/bd441a6b7c2097da49b62cae27e4f8afe9b2ea43/REGIONS.md) · [Rust diagnostic](https://github.com/groovybits/framealign/blob/6e242b4b6c9d9c277009b563738a4117262a961d/region_probe.rs) · [Generator](https://github.com/groovybits/ffmpeg-phalign/blob/bd441a6b7c2097da49b62cae27e4f8afe9b2ea43/test_regions.py) · [Votes and maps](https://github.com/groovybits/ffmpeg-phalign/blob/bd441a6b7c2097da49b62cae27e4f8afe9b2ea43/regions.json) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/bd441a6b7c2097da49b62cae27e4f8afe9b2ea43/verify_regions.py)

The Rust filter and standalone maps agreed in both orders on 102 generated comparisons. Fixed corner and ticker boxes helped on a stationary background. Motion-selected regions followed a crossing subject better. Neither method safely excluded blends. No scored pairs, filters or defaults changed.

## December 20, 2026 · Testing recovery at the end of a clip

[Experiment and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/40134d477c20a09a864c03676de7d8aac42e10c2/TAIL-PROBE.md) · [Rust diagnostic](https://github.com/groovybits/framealign/blob/7cc1d8e0787a41df809ddee0bb23630a57433065/tail_probe.rs) · [Generator](https://github.com/groovybits/ffmpeg-phalign/blob/40134d477c20a09a864c03676de7d8aac42e10c2/test_tail_probe.py) · [Frame maps](https://github.com/groovybits/ffmpeg-phalign/blob/40134d477c20a09a864c03676de7d8aac42e10c2/tail-probe.json) · [Decoded evidence](https://github.com/groovybits/ffmpeg-phalign/blob/40134d477c20a09a864c03676de7d8aac42e10c2/tail-visibility.json) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/40134d477c20a09a864c03676de7d8aac42e10c2/verify_tail_probe.py)

The Rust-backed filter and CLI agreed in both input orders on 93 generated comparisons. Six of 24 deliberate blends produced the same decoded video as clean controls. The proposed tail extension also failed on eight pairs in clips with measurable pixel differences. Both filters keep their existing matching rules.

## December 20, 2026 · Predicting local shifts from neighboring frames

[Experiment and reproduction steps](https://github.com/groovybits/ffmpeg-phalign/blob/017585e2346387c7a0eb0691ea671c30fceae502/LOCAL-DELAY.md) · [Rust probe](https://github.com/groovybits/ffmpeg-phalign/blob/017585e2346387c7a0eb0691ea671c30fceae502/local_delay.rs) · [Generator](https://github.com/groovybits/ffmpeg-phalign/blob/017585e2346387c7a0eb0691ea671c30fceae502/test_local_delay.py) · [Frame maps](https://github.com/groovybits/ffmpeg-phalign/blob/017585e2346387c7a0eb0691ea671c30fceae502/local-delay.json) · [Recount](https://github.com/groovybits/ffmpeg-phalign/blob/017585e2346387c7a0eb0691ea671c30fceae502/verify_local_delay.py)

The new Rust diagnostic estimates a local shift from two groups of neighboring frames and tests it on three separate groups. Requiring three consecutive warnings caught 34 of 1,194 incorrect full-length blend matches in 70 generated comparisons, including 16 on a new scene. It missed every 5% blend under that rule. No change to accepted pairs or defaults.

## December 20, 2026 · Testing a graphic that moves faster than the background

[Study and test commands](https://github.com/groovybits/ffmpeg-phalign/blob/7c600142f78513a4097762068b7a434737da92bf/TWO-CLOCKS.md) · [Generator](https://github.com/groovybits/ffmpeg-phalign/blob/7c600142f78513a4097762068b7a434737da92bf/test_two_clocks.py) · [Source IDs and decisions](https://github.com/groovybits/ffmpeg-phalign/blob/7c600142f78513a4097762068b7a434737da92bf/two-clocks.json) · [Independent recount](https://github.com/groovybits/ffmpeg-phalign/blob/7c600142f78513a4097762068b7a434737da92bf/verify_two_clocks.py)

In 56 generated comparisons, the standalone and FFmpeg paths agreed on 945 of 1,264 eligible pairs. They also accepted 1,055 wrong and 27 ambiguous pairs, mostly errors on blends. Native PHAlign found 882 eligible pairs with 1,391 wrong and 11 ambiguous. Checking a small moving region caught 38 of 93 wrong pairs on alternating ticks but missed all the blends. The experiment stays outside the matcher. These stress tests use a different set of clips from the replay study.

## December 20, 2026 · Withholding competing replays in bridge.9

[Source prerelease](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.9) · [Rust code](https://github.com/groovybits/framealign/blob/ecd5b6006549ad84918df5dfd92e2050d0aef7ec/replay.rs) · [Paired FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/73609130235376b47df770274174287d3da5871e/BRIDGE.md) · [Study and test commands](https://github.com/groovybits/ffmpeg-phalign/blob/73609130235376b47df770274174287d3da5871e/REPLAYS.md) · [Edit maps](https://github.com/groovybits/ffmpeg-phalign/blob/73609130235376b47df770274174287d3da5871e/replay-results.json)

Use `--guard-replays` or `guard_replays=1` to withhold a pair when either input contains a competing run. On 58 generated comparisons, the share of accepted pairs with a unique correct source rose from 93.88% to 99.17%. The check withheld 238 of 273 ambiguous pairs and kept all 4,187 correct ones. Both settings missed 81 of 4,268 unique pairs. Both input orders agreed on positions, distances, timestamps and cadence. The test also compared the decoded YUV bytes. Defaults and native PHAlign are unchanged.

## December 20, 2026 · Recovering a deletion and a hold together

[Timing experiment and rerun commands](https://github.com/groovybits/ffmpeg-phalign/blob/60fef29e008c274faa1ac2c10d29ec8ba1cdfd3c/COMPOUND.md) · [Counts](https://github.com/groovybits/ffmpeg-phalign/blob/60fef29e008c274faa1ac2c10d29ec8ba1cdfd3c/compound-totals.json) · [Verifier](https://github.com/groovybits/ffmpeg-phalign/blob/60fef29e008c274faa1ac2c10d29ec8ba1cdfd3c/verify_compound.py)

In 260 generated comparisons, a bounded Rust diagnostic found 22 additional deletion events and resolved or withheld four wrong timing estimates. It located 159 of 1,046 events with zero observed wrong calls and no previously correct timing lost. The final 20 comparisons use one held-out scene. Exact picture matches and both filters are unchanged.

## December 20, 2026 · Hard cuts and repeated shots

[Scene report and offline viewer](https://github.com/groovybits/framealign/blob/2babddc4444146a2c67f782b36a7a01033057fb1/SCENES.md) · [FFmpeg build and tests](https://github.com/groovybits/ffmpeg-phalign/blob/0f49e0b8e15001bdb869f0a24a6d7e1099afdd89/SCENES.md) · [Recorded counts](https://github.com/groovybits/ffmpeg-phalign/blob/0f49e0b8e15001bdb869f0a24a6d7e1099afdd89/scene-results.json) · [Generated edit lists](https://github.com/groovybits/ffmpeg-phalign/blob/0f49e0b8e15001bdb869f0a24a6d7e1099afdd89/scene_inputs.py)

FrameAlign [bridge.8](https://github.com/groovybits/framealign/tree/v0.3.0-alpha.9-bridge.8) adds optional hard cuts, recurring shots and possible extra intervals. Use `--scenes` on one or two inputs, or `scenes=1` with the paired Rust-backed FFmpeg filter. The native filter and the default pair decisions are unchanged.

Across 16 generated comparisons the detector located 60 of 60 authored cuts with no extra cuts. Recurrence flagged all 80 ambiguous copy pairs and no uniquely correct pair. The alternating-frame control linked the same scene even though the inputs shared no frames. Filling equal-length scenes at a fixed offset would have added two correct positions and 36 incorrect ones. The matcher keeps this evidence separate. The study is small and uses repeated scene families.

Reproduce with [the pinned Rust build](https://github.com/groovybits/ffmpeg-phalign/blob/0f49e0b8e15001bdb869f0a24a6d7e1099afdd89/BRIDGE.md#reproduce-the-build) and [the test command](https://github.com/groovybits/ffmpeg-phalign/blob/0f49e0b8e15001bdb869f0a24a6d7e1099afdd89/SCENES.md#reproduce).

## December 20, 2026 · Checking the location and length of a missing run

[Did one frame disappear?](https://github.com/groovybits/ffmpeg-phalign/blob/42a6242e8ce08740cbab4c308ef83b34a915227e/CUT-BOUNDARY.md) · [Rust probe](https://github.com/groovybits/ffmpeg-phalign/blob/42a6242e8ce08740cbab4c308ef83b34a915227e/cut_boundary.rs) · [Generate tests](https://github.com/groovybits/ffmpeg-phalign/blob/42a6242e8ce08740cbab4c308ef83b34a915227e/test_cut_boundary.py) · [200 result maps](https://github.com/groovybits/ffmpeg-phalign/blob/42a6242e8ce08740cbab4c308ef83b34a915227e/cut-boundary.jsonl) · [Totals](https://github.com/groovybits/ffmpeg-phalign/blob/42a6242e8ce08740cbab4c308ef83b34a915227e/cut-totals.json)

Three deleted pictures and two repeats can look like one deletion. On 992 generated events, adjacent matches located 108. Checking nearby alternatives kept 14 additional correct locations and rejected 32 wrong proposals at a cost of one correct location. In total 122 events were located, none misplaced and 870 left open. The Rust CLI and FFmpeg filter agreed in both orders, missing 6,681/14,312 eligible pairs and accepting 80 wrong among 7,711. The diagnostic changed no exact pairs and lost none. Keep it separate from quality scoring.

[Research commit](https://github.com/groovybits/ffmpeg-phalign/commit/42a6242e8ce08740cbab4c308ef83b34a915227e) · [Previous entry](https://github.com/groovybits/ffmpeg-phalign/commit/6ef84b646ec87eb0d3725be4bb0593102aa053bc)

Check the recorded results with Git and Python 3.10 or newer. The study includes full rerun commands and prerequisites for Rust, NumPy, FFmpeg, libx264 and ffprobe.

```sh
git clone https://github.com/groovybits/ffmpeg-phalign.git cut-boundary-tests
git -C cut-boundary-tests switch --detach 42a6242e8ce08740cbab4c308ef83b34a915227e
cd cut-boundary-tests
python3 -B verify_cut_boundary.py cut-boundary.jsonl
```

## December 20, 2026 · Tracing frame rate and bit depth through FFmpeg

[Which pictures survived?](https://github.com/groovybits/ffmpeg-phalign/blob/2433a5d9196ecb3c1570cfa18d9c67aea194ab38/SAMPLE-RELATIONS.md) · [Rust comparator](https://github.com/groovybits/ffmpeg-phalign/blob/2433a5d9196ecb3c1570cfa18d9c67aea194ab38/sample_relation.rs) · [16 generated tests](https://github.com/groovybits/ffmpeg-phalign/blob/2433a5d9196ecb3c1570cfa18d9c67aea194ab38/test_sample_relation.py) · [Per-frame results](https://github.com/groovybits/ffmpeg-phalign/blob/2433a5d9196ecb3c1570cfa18d9c67aea194ab38/sample-relations.json) · [OpenCV check](https://github.com/groovybits/ffmpeg-phalign/blob/2433a5d9196ecb3c1570cfa18d9c67aea194ab38/test_opencv_hash.py)

On a 10-bit to 8-bit FFmpeg conversion, truncation and rounding explained 0/60 pictures. A repeating 2 × 2 quantization pattern explained all the samples. Three independent rate-only decodes confirmed all 180 proposed source positions. The millisecond clock kept source frames 0, 2, 5, 6, 8, 11 and so on. An exact 1/60 clock kept all evens. After three separate single-bit edits, the cadence predicted the three missing times while sample comparison withheld all three links.

Five other rate tests located all 188 interior skips and 72 repeats. The H.264 control had no sample links. On identical thumbnails, all 4,608 generated Rust Mean64 and OpenCV PHash fingerprints agreed. Changing the resizing method changed 113/128 gradient hashes. OpenCV remains an optional test dependency. This short-clip diagnostic leaves both front ends, quality scores and defaults unchanged.

[Research commit](https://github.com/groovybits/ffmpeg-phalign/commit/2433a5d9196ecb3c1570cfa18d9c67aea194ab38) · [Previous entry](https://github.com/groovybits/ffmpeg-phalign/commit/3f7ff5516a60c82b55efc004504462e5d7ad9b0e)

Check the recorded results with Git and Python 3.10 or newer. The study includes the full commands to recreate the media, inspect your own clips and repeat the optional OpenCV comparison.

```sh
git clone https://github.com/groovybits/ffmpeg-phalign.git sample-relation-tests
git -C sample-relation-tests switch --detach 2433a5d9196ecb3c1570cfa18d9c67aea194ab38
cd sample-relation-tests
python3 -B verify_sample_relation.py sample-relations.json opencv-oracle.json
```

## December 20, 2026 · Timing a half-rate stream with a short window

[Timing with nine groups](https://github.com/groovybits/ffmpeg-phalign/blob/f715e0875b7e16a528dbce3fc1d8b7ede6cd7287/PHASE-WINDOW.md) · [Rust code](https://github.com/groovybits/ffmpeg-phalign/blob/f715e0875b7e16a528dbce3fc1d8b7ede6cd7287/phase_window.rs) · [140 generated comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/f715e0875b7e16a528dbce3fc1d8b7ede6cd7287/test_phase_window.py) · [Recorded results](https://github.com/groovybits/ffmpeg-phalign/blob/f715e0875b7e16a528dbce3fc1d8b7ede6cd7287/phase-window.json)

Which half of a 60 fps stream survived conversion to 30 fps? We ran both phases through the shared Rust matcher with four future groups. Comparing both center pictures removed three wrong timings at a cost of eight correct timings. The probe located 2,269/4,000 time positions, missed 1,731 and made zero timing errors among those proposals. It abstained on all 40 unrelated or incompatible-clock comparisons. Of the proposed times, 474 landed on blends.

Both front ends agreed on their original frame maps. Across the 100 compatible comparisons the original matcher missed 2,823/3,180 eligible pairs and accepted 77 wrong out of 434. The timing diagnostic added and removed zero exact pairs. It remains outside the quality measurement path. The released filter still buffers both inputs.

[Research commit](https://github.com/groovybits/ffmpeg-phalign/commit/f715e0875b7e16a528dbce3fc1d8b7ede6cd7287) · [Previous entry](https://github.com/groovybits/ffmpeg-phalign/commit/379d312d34e12ba99e51e5e7a12eb064a89e0845)

Check the stored counts with Git and Python 3.10 or newer. The linked study includes the full build and rerun with Rust, NumPy, FFmpeg, ffprobe and libx264.

```sh
git clone https://github.com/groovybits/ffmpeg-phalign.git phase-window-tests
git -C phase-window-tests switch --detach f715e0875b7e16a528dbce3fc1d8b7ede6cd7287
cd phase-window-tests
python3 -B verify_phase_window.py phase-window.json
```

## December 20, 2026 · Searching both sampling phases

[Two-to-one sampling](https://github.com/groovybits/ffmpeg-phalign/blob/c2f810a3024c70ba6ce21eda32f84e2c22c9a104/STRIDE.md) · [Motion across regions](https://github.com/groovybits/ffmpeg-phalign/blob/c2f810a3024c70ba6ce21eda32f84e2c22c9a104/TILE-MOTION.md) · [Compression and picture identity](https://github.com/groovybits/ffmpeg-phalign/blob/c2f810a3024c70ba6ce21eda32f84e2c22c9a104/RESIDUAL.md)

We tried both sampling phases on 40 clean generated comparisons. The baseline found 257/1,600 pairs. The two extra searches proposed another 1,150 correct pairs and zero wrong ones. Adding a single 5% blend per clip exposed 29 additional wrong matches. Use the proposals to study timing. Keep them out of fidelity measurements.

A separate five-position motion warning flagged 44 of 1,319 wrong pairs and zero of 4,501 correct pairs across 120 comparisons, all 44 in two scene families. In a small-edit test, nine of 108 distinct changed inputs decoded identically to their controls over all 80 pictures. The studies overlap. Neither the numbers nor the encoder settings represent an overall accuracy rate.

The standalone CLI and the Rust-backed FFmpeg filter agreed in both orders. The experimental rules run offline in Python. Bridge.7 and its defaults are unchanged.

[Motion and equality tests](https://github.com/groovybits/ffmpeg-phalign/commit/b1319b30efbdf49bb16abf0cdde00d8437b28815) · [Regional warnings and cadence](https://github.com/groovybits/ffmpeg-phalign/commit/ee5c10376ef9e3e099d1005fde192b3fcfb744bb) · [Phase search](https://github.com/groovybits/ffmpeg-phalign/commit/c2f810a3024c70ba6ce21eda32f84e2c22c9a104) · [Previous research entry](https://github.com/groovybits/ffmpeg-phalign/commit/f8a55d47a10d029d20d50ecfcc7bf0396d49598f)

Start in an empty directory. Follow the build instructions in each study. The last command below checks the recorded pairs without compiling the matcher.

```sh
git clone https://github.com/groovybits/ffmpeg-phalign.git phase-tests
git -C phase-tests switch --detach c2f810a3024c70ba6ce21eda32f84e2c22c9a104
cd phase-tests
python3 -B verify_stride.py residual-results/stride.json residual-results/tile-cadence.json
```

## December 20, 2026 · When blending starts again

[Blend and compression study](https://github.com/groovybits/ffmpeg-phalign/blob/3e0dc3ecade02aa4b789c07ea9a50d34ef14d40e/BLEND-GRID.md) · [Restart and alternating-frame tests](https://github.com/groovybits/ffmpeg-phalign/blob/3e0dc3ecade02aa4b789c07ea9a50d34ef14d40e/RESTART.md) · [Per-pair evidence](https://github.com/groovybits/ffmpeg-phalign/blob/3e0dc3ecade02aa4b789c07ea9a50d34ef14d40e/blend-restart.json)

The Rust CLI and FFmpeg adapter agreed in both orders. The 48-encode H.264 comparison varied blend strength independently from compression. With no blending, the matcher recovered 556/640 pictures at CRF 31 and 236/640 at CRF 39, with zero wrong pairs in both groups. The set includes 32 encodes from the earlier study.

We traced three lost matches to motion votes from earlier blended pictures. Discounting those votes recovered the three pairs. When blending restarted after a pause, the experiment increased wrong acceptances from 22 to 33 of 60 restart positions. We rejected the change. In separate timing controls, bridge.7 accepted zero pairs in 30 opposite-phase comparisons and recovered 400/400 on ten positive controls. These are generated examples. No matcher or default changed.

[48-encode comparison](https://github.com/groovybits/ffmpeg-phalign/commit/c4e5651867771b9bea4b216c09f1419588d92cdb) · [Restart controls](https://github.com/groovybits/ffmpeg-phalign/commit/3e0dc3ecade02aa4b789c07ea9a50d34ef14d40e) · [Previous research entry](https://github.com/groovybits/ffmpeg-phalign/commit/e98effddfa3a734dec4eca20027a754275ab5a4a)

To reproduce, start with a clean directory and follow the build instructions in the two linked studies at the revision below.

```sh
git clone https://github.com/groovybits/ffmpeg-phalign.git pause-tests
git -C pause-tests switch --detach 3e0dc3ecade02aa4b789c07ea9a50d34ef14d40e
cd pause-tests
```

## December 20, 2026 · Matches after a blend

[441fe65](https://github.com/groovybits/ffmpeg-phalign/commit/441fe65f98d59943f50099389142d168e8704bca) added the [generated scenes](https://github.com/groovybits/ffmpeg-phalign/blob/441fe65f98d59943f50099389142d168e8704bca/tail_scenes.py), [decoded-frame controls](https://github.com/groovybits/ffmpeg-phalign/blob/441fe65f98d59943f50099389142d168e8704bca/test_tail_context.py) and [downstream quality checks](https://github.com/groovybits/ffmpeg-phalign/blob/441fe65f98d59943f50099389142d168e8704bca/test_tail_metrics.py). [48f2851](https://github.com/groovybits/ffmpeg-phalign/commit/48f2851a82cda5603b2c74a9327034781fa3c4d9) linked the earlier source prerelease to its paired build.

[Study and commands](https://github.com/groovybits/ffmpeg-phalign/blob/441fe65f98d59943f50099389142d168e8704bca/TAIL-CONTEXT.md) · [Per-frame evidence](https://github.com/groovybits/ffmpeg-phalign/blob/441fe65f98d59943f50099389142d168e8704bca/tail-context.json) · [Metric checks](https://github.com/groovybits/ffmpeg-phalign/blob/441fe65f98d59943f50099389142d168e8704bca/paired-tail-metrics.json) · [Engineering note](https://ensomnia.net/lab/news/after-the-blend/)

We crossed the decoded beginnings and endings of generated clips. On 11 comparisons, ordinary H.264 compression changed all 121 frames after the last blend. Forcing a keyframe at position 69 made all 121 frames byte-identical between the clean and edited copies. The earlier pictures still changed three match decisions. On the eight new edited comparisons the forced keyframe gained seven valid ending pairs and lost four.

The shared Rust CLI and FFmpeg filter agreed in both directions. Across 12 fixed encodes Rust missed 8/732 eligible pairs and accepted 86 wrong out of 810. Across 32 new encodes it missed 767/1,952 and accepted 136 wrong out of 1,321. All wrong matches involved blends. The scenes are synthetic and related. Keep bridge.7 unchanged and isolate which decisions depend on motion before the edit.

Native PHAlign missed 4/732 and accepted 212 wrong out of 940 on the fixed group. On the new group it missed 1,454/1,952 and accepted 60 wrong out of 558. Against native PHAlign, Rust gained two correct pairs and lost six on the fixed scenes. It gained 777 and lost 90 on the new scenes.

Use Python 3.10+, NumPy, FFmpeg with libx264 and FFV1, ffprobe, Rust, Make, a C compiler, curl, patch, tar and xz. From a clean directory, run the following with a regular FFmpeg on PATH.

```sh
set -e
git clone --branch v0.3.0-alpha.9-bridge.7 https://github.com/groovybits/framealign.git tail-core
git clone https://github.com/groovybits/ffmpeg-phalign.git tail-tests
git -C tail-tests switch --detach 441fe65f98d59943f50099389142d168e8704bca
cargo build --manifest-path tail-core/Cargo.toml --release --offline --locked
cd tail-tests
sh build-bridge.sh ../tail-core > build-tail.log
FF=$(sed -n 's/^Research executable: //p' build-tail.log)
test -x "$FF"
python3 -B test_tail_context.py ../tail-core/target/release/framealign "$FF" run-context.json
python3 -B test_tail_metrics.py "$FF" run-context.json run-metrics.json
```

## Native filters and helper

[**v0.1.0-alpha.2 source prerelease**](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.2) · [Tagged source](https://github.com/groovybits/ffmpeg-phalign/tree/6fd40518c0208403f50d04fd8a8efe4ce74f7ff0) · [Changes since alpha.1](https://github.com/groovybits/ffmpeg-phalign/compare/52e64a839379bfb54ce8f553c9793d24e38ba8a3...6fd40518c0208403f50d04fd8a8efe4ce74f7ff0)

- [390c629](https://github.com/groovybits/ffmpeg-phalign/commit/390c629447357f019588a7ba0a6635cb6c1558b7) added the main branch guide to the Rust experiment. The native implementation stayed at the tagged version.
- [6fd4051](https://github.com/groovybits/ffmpeg-phalign/commit/6fd40518c0208403f50d04fd8a8efe4ce74f7ff0) added explicit hash selection, mixture review and overlay recovery to the two-pass helper. The [metric test](https://github.com/groovybits/ffmpeg-phalign/blob/6fd40518c0208403f50d04fd8a8efe4ce74f7ff0/test_framealign.py) compared 119 pairs and two gaps. PSNR, SSIM and optional VMAF agreed per pair. In a separate lossless control, the Rust pass withheld three blends and kept 117 genuine pairs in both directions.
- [bd6b640](https://github.com/groovybits/ffmpeg-phalign/commit/bd6b640a73354682e393c3d396fda06308a3c7c8) added opt-in `sadd=1` for luma and chroma comparisons. Color broke a luma tie on 23 of 23 eligible pairs. A shifted color ramp, static holds and disjoint frames tested false offsets. The format test covered 20 pixel formats.
- [52e64a8](https://github.com/groovybits/ffmpeg-phalign/commit/52e64a839379bfb54ce8f553c9793d24e38ba8a3) introduced the alpha.1 build identifier and optional channel measurements in reports.
- [c509994](https://github.com/groovybits/ffmpeg-phalign/commit/c509994353fa024c63efa78a02420f8337dc7378) introduced the 64-bit `phash` filter, two-output `phalign`, paired quality reports, the Rust map option and a generated edit demo.

## Experimental Rust bridge

[f85ff59](https://github.com/groovybits/ffmpeg-phalign/commit/f85ff59883edbbf613b57b2f65b81324f09eacbf) collected the native and adapter histories and test instructions here. The [bridge.7 source prerelease](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.7) uses the adapter at [a9029d6](https://github.com/groovybits/ffmpeg-phalign/blob/a9029d655d65533cffab89d6cea2bc9bf91afb12/BRIDGE.md). Rebuild to pick up the new matcher.

The bridge numbers identify the **FrameAlign core** paired with each adapter revision. They are independent of the native PHAlign version. Each row links to the adapter change, the matching Rust source and its evidence.

| Adapter | Rust core | What changed and what the tests found |
| --- | --- | --- |
| [a9029d6](https://github.com/groovybits/ffmpeg-phalign/commit/a9029d655d65533cffab89d6cea2bc9bf91afb12) | [bridge.7](https://github.com/groovybits/framealign/tree/4d86476f08d5eec51bcb75e60a303fe0d1d35a11) | The [late replay test](https://github.com/groovybits/ffmpeg-phalign/blob/a9029d655d65533cffab89d6cea2bc9bf91afb12/test_late_replay.py) found 80 pairs after 144 pictures. When each input reached 240 pictures, a second copy of the opening made all 80 ambiguous. Even 64 additional pictures could not establish uniqueness across the entire file. |
| [816c98e](https://github.com/groovybits/ffmpeg-phalign/commit/816c98ebd8bbcfaa03e2701b96024f6291187b3c) | [bridge.7](https://github.com/groovybits/framealign/tree/4d86476f08d5eec51bcb75e60a303fe0d1d35a11) | Four consecutive reciprocal choices can redirect a search. Two adjacent proposals must pass independently to extend a confirmed sequence. The [four-codec study](https://github.com/groovybits/ffmpeg-phalign/blob/816c98ebd8bbcfaa03e2701b96024f6291187b3c/SEQUENCE.md) found 261 more correct pairs and lost none. |
| [dff21f9](https://github.com/groovybits/ffmpeg-phalign/commit/dff21f96d9a4e401f22357db84f49030d4476e78) | [bridge.6](https://github.com/groovybits/framealign/tree/ad7ccc64f85477c69cb983ea6348d89f459e7707) | A [hold followed by a skip](https://github.com/groovybits/ffmpeg-phalign/blob/dff21f96d9a4e401f22357db84f49030d4476e78/EXCURSION.md) can hide a short offset. Across 648 comparisons, wrong identities fell from 8 to 3 and ambiguous copies from 22 to 4. Misses stayed at 18,611 of 50,592. |
| [f34b1c6](https://github.com/groovybits/ffmpeg-phalign/commit/f34b1c6a36cdf40c12db9820516f5b7e918d6871) | [bridge.5](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.5) | [Small moving regions](https://github.com/groovybits/ffmpeg-phalign/blob/f34b1c6a36cdf40c12db9820516f5b7e918d6871/SPARSE.md) helped the matcher reject 166 more false pairs across 144 edited comparisons without losing a correct pair. The adapter fixed 11 mismatched BT.709 hash distances out of 48 and checked the decoded output bytes. |
| [05ab6fb](https://github.com/groovybits/ffmpeg-phalign/commit/05ab6fb820fe2d04331a8bdc9d56bc983020feab) | [bridge.4](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.9-bridge.4) | A [neighboring exposure check](https://github.com/groovybits/ffmpeg-phalign/blob/05ab6fb820fe2d04331a8bdc9d56bc983020feab/EXPOSURE.md) withheld 179 wrong pairs across three groups and lost no correct pairs. A keyframe control showed that compression history can affect an unchanged picture. |
| [2c1d72f](https://github.com/groovybits/ffmpeg-phalign/commit/2c1d72ff2ae79ff6d74476012f4f80bf801b3338) | [bridge.3](https://github.com/groovybits/framealign/tree/e794deb38888f806d0c6c35a91402205421cfd00) | A [seven-frame motion study](https://github.com/groovybits/ffmpeg-phalign/blob/2c1d72ff2ae79ff6d74476012f4f80bf801b3338/MOTION-WINDOWS.md) gained 63 true pairs on the fixed cases but added one wrong match. These proposals remained diagnostic. |
| [e057d33](https://github.com/groovybits/ffmpeg-phalign/commit/e057d33ab79eae671b8430f1515e647dd8f93f53) | [bridge.3](https://github.com/groovybits/framealign/tree/e794deb38888f806d0c6c35a91402205421cfd00) | [Surrounding motion](https://github.com/groovybits/ffmpeg-phalign/blob/e057d33ab79eae671b8430f1515e647dd8f93f53/CONTEXT.md) reduced wrong matches from 3 to 1 on the 54 reference comparisons. A separate weave and shape set lost one correct pair. |
| [be5a764](https://github.com/groovybits/ffmpeg-phalign/commit/be5a764032040d7f0093e06f03f5126c55dfc4f5) and [c775ec1](https://github.com/groovybits/ffmpeg-phalign/commit/c775ec1332aefe795e9619345ad727d80ba6e9ec) | [bridge.2](https://github.com/groovybits/framealign/tree/ffb8a46edb94822c28f3c635c6d1a491dbb7300f) | The [paired zoom control](https://github.com/groovybits/ffmpeg-phalign/blob/be5a764032040d7f0093e06f03f5126c55dfc4f5/PAIRED-ZOOM.md) found 22 of 23 blended pictures still accepted at H.264 CRF 39. A larger grid flagged nine more blends but also flagged 13 more clean pictures. |
| [1d7f7d5](https://github.com/groovybits/ffmpeg-phalign/commit/1d7f7d55aa4cf7e05db6cf7b8c788375d5a13bda) | [bridge.2](https://github.com/groovybits/framealign/tree/ffb8a46edb94822c28f3c635c6d1a491dbb7300f) | Optional [texture recovery and blend checks](https://github.com/groovybits/ffmpeg-phalign/blob/1d7f7d55aa4cf7e05db6cf7b8c788375d5a13bda/ACCURACY.md) ran on 142 comparisons. A fresh 48-case challenge still had 34 wrong pairs. |
| [9c47a7c](https://github.com/groovybits/ffmpeg-phalign/commit/9c47a7cf8af4c06c9484a9a818614590d0d3aa20) | [bridge.1](https://github.com/groovybits/framealign/tree/795689021024ebe696d8d1747644d6ffc140ae19) | The [first adapter](https://github.com/groovybits/ffmpeg-phalign/blob/9c47a7cf8af4c06c9484a9a818614590d0d3aa20/BRIDGE.md) passed thumbnails and source timestamps to Rust. Enabling distant recovery increased correct pairs from 510 to 870 of 870 across 11 gap and cadence cases, with no wrong or repeated matches. |

## Reading the measurements

The test harness checks both input orders and counts each comparison once. An eligible pair has a unique known source identity on both sides. A blend can occupy the correct time and still be wrong. Repeated copies are reported separately when the test labels them.

### Four codecs, bridge.6 to bridge.7

The [recorded results](https://github.com/groovybits/ffmpeg-phalign/blob/816c98ebd8bbcfaa03e2701b96024f6291187b3c/sequence-summary.json) cover 192 generated comparisons. Each codec has 3,068 eligible pairs.

| Candidate | Correct before | Correct after | Added | Missed after | Wrong after | Ambiguous copies after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| H.264 | 1,712 | 1,759 | 47 | 1,309 | 122 | 36 |
| HEVC | 2,043 | 2,067 | 24 | 1,001 | 128 | 42 |
| VP9 | 2,428 | 2,549 | 121 | 519 | 127 | 48 |
| AV1 | 2,461 | 2,530 | 69 | 538 | 126 | 48 |
| **Total** | **8,644** | **8,905** | **261** | **3,367** | **503** | **174** |

Misses fell from 3,628 to **3,367 of 12,272 eligible**. Wrong matches stayed at 503, first among 9,321 accepted pairs and then among **9,582 accepted pairs**. Of those errors, 499 involved blends. Neither build resolved the 174 accepted copies. No correct pair was lost and no wrong match or copy was added. A 600-frame lead followed by a 30-frame interruption accounted for 119 of the 261 gains. The same two scenes recur across encodes and informed the copy check. Other material can behave differently.

### Fixed reference set

These 54 comparisons use a different denominator. Each configuration had 3,359 eligible pairs. The native window sizes, hash settings and buffering differ from the Rust profiles.

| Configuration | Correct | Missed | Wrong / accepted |
| --- | ---: | ---: | ---: |
| [Native, window 8 and SADD](https://github.com/groovybits/ffmpeg-phalign/blob/9c47a7cf8af4c06c9484a9a818614590d0d3aa20/parity.json) | 2,406 | 953 | 210 / 2,616 |
| [Native, window 32 and SADD](https://github.com/groovybits/ffmpeg-phalign/blob/9c47a7cf8af4c06c9484a9a818614590d0d3aa20/parity.json) | 2,659 | 700 | 208 / 2,867 |
| [Shared Rust, initial profile](https://github.com/groovybits/ffmpeg-phalign/blob/9c47a7cf8af4c06c9484a9a818614590d0d3aa20/parity.json) | 2,673 | 686 | 99 / 2,772 |
| [Shared Rust, texture and blend guard](https://github.com/groovybits/ffmpeg-phalign/blob/1d7f7d55aa4cf7e05db6cf7b8c788375d5a13bda/parity-detail.json) | 3,248 | 111 | 3 / 3,251 |
| [Shared Rust, context enabled](https://github.com/groovybits/ffmpeg-phalign/blob/e057d33ab79eae671b8430f1515e647dd8f93f53/parity-context.json) | 3,248 | 111 | 1 / 3,249 |

## Reproduce the tests

Start each build in a fresh directory. Both builds need Git, a POSIX shell, a C toolchain, Make, curl, patch, tar with XZ support, and `shasum` or `sha256sum`. Use NASM on x86. Each script verifies the FFmpeg 9.0.1 archive and builds locally. Set `FFMPEG_ARCHIVE` to an existing archive to skip the download. No installation step is required.

Keep Python assertions enabled. Use Python 3.10 or later and a separate full `ffmpeg` on `PATH` with `testsrc2`, FFV1 and libx264 for generated media. The Rust comparisons require Cargo and Rust 1.75 or newer. Install NumPy for the bridge tests. Codec versions can change the counts.

### Native filters and the two-pass comparison

The first five commands after `set -e` build and test the native filters. The remaining commands compare the native output with the [FrameAlign alpha.8 prerelease](https://github.com/groovybits/framealign/releases/tag/v0.3.0-alpha.8).

```sh
set -e
git clone --branch v0.1.0-alpha.2 https://github.com/groovybits/ffmpeg-phalign.git native
sh native/build.sh
python3 -B native/demo.py native/ffmpeg-phalign demo
python3 -B native/test_sadd.py native/ffmpeg-phalign
python3 -B native/test_formats.py native/ffmpeg-phalign

git clone --branch v0.3.0-alpha.8 https://github.com/groovybits/framealign.git standalone
cargo build --manifest-path standalone/Cargo.toml --target-dir standalone/target --locked --offline --release
python3 -B native/test_framealign.py native/ffmpeg-phalign standalone/target/release/framealign paired
```

Check `demo/results/map.json`. Both clips have 120 pictures. The edit omits reference frame 27 and inserts a black frame at candidate index 77, counting from zero. The other 119 pairs feed PSNR and SSIM. For VMAF, install libvmaf and pkg-config, add `--enable-libvmaf` to the build command and append `--vmaf` to the demo and two-pass test.

### Shared Rust and FFmpeg

Use the following block for all four codecs. The full FFmpeg on `PATH` also needs libx265, libvpx-vp9 and libsvtav1. The local adapter build needs libdav1d and pkg-config. For H.264 alone, omit the three extra configure flags after `../core` on the build line and change the loop to `for codec in h264`.

```sh
set -e
git clone --branch research/rust-bridge https://github.com/groovybits/ffmpeg-phalign.git adapter
git -C adapter switch --detach a9029d655d65533cffab89d6cea2bc9bf91afb12
git clone --branch research/ffmpeg-bridge https://github.com/groovybits/framealign.git core
git -C core switch --detach 4d86476f08d5eec51bcb75e60a303fe0d1d35a11
git -C core worktree add --detach ../previous ad7ccc64f85477c69cb983ea6348d89f459e7707
cargo build --manifest-path previous/Cargo.toml --target-dir previous/target --locked --offline --release
cargo build --manifest-path core/Cargo.toml --target-dir core/target --locked --offline --release
cd adapter
sh build-bridge.sh ../core --enable-parser=hevc,vp9,av1 --enable-decoder=hevc,vp9,libdav1d --enable-libdav1d > build.log
FF=$(sed -n 's/^Research executable: //p' build.log)
test -x "$FF"
CLI=../core/target/release/framealign
OLD=../previous/target/release/framealign
python3 -B test_bridge.py "$FF" "$CLI" --enhanced --context
python3 -B test_matrix.py "$CLI" "$FF"
python3 -B test_late_replay.py "$CLI" "$FF"
for codec in h264 hevc vp9 av1
do
    python3 -B test_sequence.py "$OLD" "$CLI" "$FF" "$codec.json" --codec "$codec" --check
done
```

The sequence test checks indices, hash distances, timestamps and cadence steps. It fails if a new wrong pair or copy appears, or a correct pair disappears. Run the following in the same shell from `adapter` to compare the pinned bridge with the native filter on the fixed set. The phase branch supplies generated cases only.

```sh
git clone --branch research/phase-check https://github.com/groovybits/framealign.git ../fixtures
git -C ../fixtures switch --detach 778bdc4cd7fa1faefe0e7a07e7598dfe0fcca8cf
python3 -B test_parity.py "$FF" "$CLI" ../fixtures --enhanced --context --json rerun.json
```

The bridge accepts fixed-size, limited-range 8-bit YUV420P inputs. Normalize resolution and color before scoring. Check the gaps alongside any averages. A run can score only its easiest frames and give an overly optimistic impression of quality.

## Credits and license

Copyright © 2026 Christi Kennedy. [LGPL-2.1-or-later](https://github.com/groovybits/ffmpeg-phalign/blob/main/LICENSE). The [notices](https://github.com/groovybits/ffmpeg-phalign/blob/main/NOTICE) preserve the original FFmpeg licensing and the MIT attribution to GB. See the [development note](https://github.com/groovybits/ffmpeg-phalign/blob/main/README.md#development) and the [FrameAlign research log](https://github.com/groovybits/framealign/blob/main/RESEARCH.md).

### December 20 documentation and test history

- [`ac448bd`](https://github.com/groovybits/ffmpeg-phalign/commit/ac448bdcffb79c6ad68ec274d6be11864092269f) Verify both Rust packages against a known edit in both input orders
- [`bf183b9`](https://github.com/groovybits/ffmpeg-phalign/commit/bf183b92bbd46962114505d55b02f2264ef056b7) Link the blend quality comparison and repeated brightness tests
- [`455c816`](https://github.com/groovybits/ffmpeg-phalign/commit/455c8169b29199d1d0d60a3b9fae532f2006d851) Link the short-gap recovery study and compressed video evidence
- [`15640e8`](https://github.com/groovybits/ffmpeg-phalign/commit/15640e81673855733b221cbc618bd84811244046) Document bridge.10 color timing results and link the reproducible comparison
- [`d0a08a0`](https://github.com/groovybits/ffmpeg-phalign/commit/d0a08a001eb6b9040b841775a49933ec8c359b58) Link the chroma motion study and its single-plane limits
- [`575c25a`](https://github.com/groovybits/ffmpeg-phalign/commit/575c25a1eed67a087d72220fd7c9b7c99ba8e0e0) Link color and combined fingerprint results with their limits
- [`d4cebcf`](https://github.com/groovybits/ffmpeg-phalign/commit/d4cebcfcd0700828c1aba4e8c46890bfa39bbcfc) Link the regional fingerprint study and reproducible edit maps
- [`a727ef7`](https://github.com/groovybits/ffmpeg-phalign/commit/a727ef70dbedfc616e43bfe10705185cb04fb012) Document Rust parity and end-blend counterexamples
- [`c2bc609`](https://github.com/groovybits/ffmpeg-phalign/commit/c2bc6093f8ccba35b28fe53235ee1dca296992f0) Link the local delay diagnostic, generated blend controls and limits
- [`aed0cdd`](https://github.com/groovybits/ffmpeg-phalign/commit/aed0cddf8b87f6e01d7e9ae5aef93e864b10570f) Link mixed-cadence measurements, limitations and reproducible tests
- [`706befc`](https://github.com/groovybits/ffmpeg-phalign/commit/706befc6230aabb1f705e207c4263ae30d8a80f3) Link bridge.9, replay accuracy results and reproducible tests
- [`baf2dc4`](https://github.com/groovybits/ffmpeg-phalign/commit/baf2dc46c03878986e4323c0da4975c1e2cb6c62) Link the two-edit timing study and its generated controls
- [`fd4e186`](https://github.com/groovybits/ffmpeg-phalign/commit/fd4e1860dfe84a2f19be983d6a3e662c85cedd44) Index the bridge.8 scene tests and document the alternating-frame control
- [`dc7132d`](https://github.com/groovybits/ffmpeg-phalign/commit/dc7132d5c6c4a3bcd06030b4d7b55a1da643154c) Index the single-cut probe and reproducible timing controls

<details>
<summary>Additional research and documentation commits through December 21, 2026</summary>

* [b45126e](https://github.com/groovybits/ffmpeg-phalign/commit/b45126ead8b724d55dc955d89d841cf19bf1cda9) · Publish paired locked-frame results with fresh overlay controls and verified metric inputs
* [32757ec](https://github.com/groovybits/ffmpeg-phalign/commit/32757ecac584fd9cf70a26c30012c38ed9463434) · Audit locked splice pairs in Rust and FFmpeg and test pooled detail on two sources
* [3f450ca](https://github.com/groovybits/ffmpeg-phalign/commit/3f450ca3a6e66951a653fd5f7cbec3b348caa987) · Publish the paired edge and deletion study with cut, blend and scaling controls
* [f40e5ae](https://github.com/groovybits/ffmpeg-phalign/commit/f40e5aece02125f2fce16f8aa9c7c64f12177b44) · Publish the broadcast geometry audit, isolated blend checks and quality reproduction
* [a5a33f0](https://github.com/groovybits/ffmpeg-phalign/commit/a5a33f0285ca1fef90b8b2565f9820cce9a34ada) · Measure normalization gains, echo exclusions and unchanged quality-filter pixels
* [ed2ce1d](https://github.com/groovybits/ffmpeg-phalign/commit/ed2ce1d294dfbcb9910c6c10d84751c915ce50da) · Test reciprocal temporal changes on three zero-distance AVC slips and 43 controls
* [80c033a](https://github.com/groovybits/ffmpeg-phalign/commit/80c033a0d6f8d65faa41b1215de269fea71d4baf) · Separate platform calibration from re-encoding changes with checked Linux results
* [fd94960](https://github.com/groovybits/ffmpeg-phalign/commit/fd9496033082dca49d16da06fa6112f24ce9095c) · Calibrate three VMAF models with deterministic raw pictures independent of the encoder
* [1ff7219](https://github.com/groovybits/ffmpeg-phalign/commit/1ff721931159872d936f421b540fcd75caaf07f6) · Publish RC1 coverage, failure categories and model evidence for 397 short comparisons
* [906cf86](https://github.com/groovybits/ffmpeg-phalign/commit/906cf86e0567d6ac0b000c5de09cd8499964ca2f) · Check SD transport, HDR conversion and three explicit VMAF models in reproducible builds
* [3ead8d2](https://github.com/groovybits/ffmpeg-phalign/commit/3ead8d2d3577ea5a4eba769ecfc163d641fbc418) · Freeze alignment benchmark v1 source groups, edit truth and two-engine checks before evaluation
* [c08be36](https://github.com/groovybits/ffmpeg-phalign/commit/c08be3679c5834ddf17768a0e589b047ee405946) · Record multi-region matcher results and reproducible rendition checks
* [336a377](https://github.com/groovybits/ffmpeg-phalign/commit/336a3774ff2e4328f0cf3e16a8c9e03f5a5353ce) · Index the initial-pair review and its independent limits
* [afc221f](https://github.com/groovybits/ffmpeg-phalign/commit/afc221f21e0a48e0b3859383698d4c6455f4e25c) · Link the retained-neighbor results and regional timestamp fix
* [e6d9ce9](https://github.com/groovybits/ffmpeg-phalign/commit/e6d9ce9a398e1959ecb9bc0a00722cc1ebd63bce) · Link the skipped-picture and retained-neighbor comparison
* [90ce913](https://github.com/groovybits/ffmpeg-phalign/commit/90ce9133f44716f3d5d1e952231e0bf2e773a5b9) · Link cadence recovery and the paired local blend experiment
* [fbbb9db](https://github.com/groovybits/ffmpeg-phalign/commit/fbbb9db444dd13072fe54c00e3837e1397060b9f) · Use the persistent motion check in the FFmpeg regional filters
* [5f26136](https://github.com/groovybits/ffmpeg-phalign/commit/5f26136b882b78bf286d84f43f3b16cf94412762) · Pin the multi-region Rust review for FFmpeg framealign and avalign
* [4a8a01c](https://github.com/groovybits/ffmpeg-phalign/commit/4a8a01c63168d844e787447212d47d2286b4de5f) · Report initial-pair exclusions in framealign and avalign with the regional v2 bridge
* [b2420d8](https://github.com/groovybits/ffmpeg-phalign/commit/b2420d86b7636fb8050144a577f8007601c9e415) · Pin both regional filters to the retained-neighbor motion check
* [158f584](https://github.com/groovybits/ffmpeg-phalign/commit/158f5840d971992ee0e98e0b5bbaaefda6430e6c) · Pin the Rust cadence matcher and document how to relink both regional filters
* [1e2709d](https://github.com/groovybits/ffmpeg-phalign/commit/1e2709ddef3c8821150b4c63f0053752ffa89020) · Connect framealign and avalign to the shared Rust regional search and test strict inputs
* [3de899f](https://github.com/groovybits/ffmpeg-phalign/commit/3de899fb6b960688b51d9accde22baef430d0517) · Expose conditional file recovery to framealign and avalign and test both directions
* [c234e5e](https://github.com/groovybits/ffmpeg-phalign/commit/c234e5e48dae5b97a4dfdfdd003cf8bbb6500312) · Compare guarded Rust and FFmpeg recovery on generated replays, edits, weak blends and cadence controls
* [50441e8](https://github.com/groovybits/ffmpeg-phalign/commit/50441e8439b082e827a621446fd001fe3149d918) · Link the replay control results and document the distinct-take failure
* [87d8a85](https://github.com/groovybits/ffmpeg-phalign/commit/87d8a856c820e040f98f96fcdcf1692a563b6880) · Document the Beta 1 FFmpeg paths and known limitations
* [dd150a8](https://github.com/groovybits/ffmpeg-phalign/commit/dd150a8c9db1bf1dd7276069fd1e7f93b6ffb4fd) · Link the conditional relock results and three-picture limit
* [8df00ec](https://github.com/groovybits/ffmpeg-phalign/commit/8df00ecae0772aba64eef25c2a15a2e043e93067) · Document where neighboring blends can flag a clean frame
* [43bb7e8](https://github.com/groovybits/ffmpeg-phalign/commit/43bb7e8fd5aa1e43881d5febc268584904899a64) · Record the blend results, false alarms and reproducible Alpha 3 tests
* [745e911](https://github.com/groovybits/ffmpeg-phalign/commit/745e911febb47264d01876a3152395046ae4d4d4) · Document the replay correction and link the Alpha 3 recovery evidence
* [a5c1444](https://github.com/groovybits/ffmpeg-phalign/commit/a5c14442cd427da974908781aea5aafdfb111a7e) · Link the two-channel results and reproduction steps from the changelog
* [13fd619](https://github.com/groovybits/ffmpeg-phalign/commit/13fd6196aa7ab632d9c2437f676e829625a8d962) · Link the measured motion and stationary patch comparison
* [384e624](https://github.com/groovybits/ffmpeg-phalign/commit/384e624213945764d47831b8882a066b064727aa) · Link the color visibility study and report the limits of the tile check
* [53125fc](https://github.com/groovybits/ffmpeg-phalign/commit/53125fc62e4bae0e670e7b267ed1d246d670b333) · Link the temporal peak study and separate strong from weak pulse results
* [080b9c2](https://github.com/groovybits/ffmpeg-phalign/commit/080b9c2310f85ce6d253561f130b72ffd25567e1) · Link the compressed chroma study and record the held-out loss
* [add2e4a](https://github.com/groovybits/ffmpeg-phalign/commit/add2e4a365808d4c8a4923642aa979e5a24ab4a2) · Link the commercial break research roadmap and scene controls
* [8ab07a3](https://github.com/groovybits/ffmpeg-phalign/commit/8ab07a3e566286461dffa775e5d26098c5a5520a) · Link the late sound cut experiment and quantify modified second choices
* [e1209b5](https://github.com/groovybits/ffmpeg-phalign/commit/e1209b5c8b4d55c020b7d2db49fb9f4730ae7378) · Link the compressed recovery proof and document two displaced candidates
* [dad2b33](https://github.com/groovybits/ffmpeg-phalign/commit/dad2b3304bba30dedfffd3c1ae217436fa3c4670) · Pin the published sound-hint measurements and test revision

</details>
