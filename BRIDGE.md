# A Rust matcher inside an FFmpeg graph

## Fetching the FFmpeg source

Both build scripts check the expected SHA-256 before extracting. Set `FFMPEG_ARCHIVE` to a local FFmpeg 9.0.1 tar.xz to skip the download. Otherwise curl allows 15 seconds to connect and 180 seconds per attempt. A transfer below 1 KiB/s for 30 seconds times out. Curl can retry transient failures twice while the retry window is open. A checksum mismatch stops the build.

## Regional recovery · research preview

Build this branch against the [tested bridge.17 Rust revision](https://github.com/groovybits/framealign/tree/26c4d359c6f228cec0539eafc472d73630e3e8db). Neither the older native `phalign` filter nor ordinary filter calls turn this on. Use completed, bounded files. The CLI and the adapter call the same Rust picture search. Start with the picture-only pass and add guidance only if you have suitable audio or a verified common clock.

For equal counts with regular clocks, [the shared Rust pass](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#same-clock-picture-changes) checks local uniqueness in both directions and two consecutive changes in multiple regions. With `guard_chroma=1`, four interior votes plus one matching endpoint can also identify a shifted color crawl at a shared end. Analysis uses the same limited-range yuv420p input as before. Both output pads retain the selected input samples and receive the paired output clock.

For 1:2 and 2:1 conversion, the [three-anchor check](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#filling-gaps-at-double-or-half-rate) tests only positions inside two confirmed intervals. The core compares each candidate against its neighbors on both inputs. It can redistribute the nine voting regions inside common black side bars without cropping the FFmpeg outputs. The optional check applies to completed inputs of up to 256 pictures per side. Use the regional settings below with this Rust revision. The standalone C filter has no new mode.

With regional recovery enabled, the shared Rust core checks short isolated matches around 50 or 60 pictures per second for reversed field timing. When alternating motion disagrees but motion two frames apart stays consistent, it can withhold the suspect pairs from both output pads. The check needs 25 pictures. It never swaps fields or changes the delivered pixels. The filter options and ABI are unchanged.

On short completed files, regional recovery now looks for first matches by comparing motion into and out of each frame. Both directions must agree on the same transition and neighboring transitions must confirm the timing. This fallback requires an empty initial path, regular equal or 2:1 rates and at most 256 frames per input. Existing size limits apply.

With `avalign=regional_recovery=1`, a 2:1 conversion can also use acoustic fingerprints to guide a search beyond three or more consistent picture matches. Both picture changes must agree over equal time intervals. The original samples still feed the output pads. A shared soundtrack alone cannot admit a frame. Use the picture-only `framealign` filter if either input has no audio.

```sh
sh build-bridge.sh "$CORE"
# Set FF to the executable printed by the build and CLI to the corresponding release-mode Rust build.
export FRAMEALIGN_FFMPEG="$FF"
"$FF" -nostdin -noauto_conversion_filters -i a.mkv -i b.mkv \
  -filter_complex '[0:v][1:v]framealign=regional_recovery=1:file_recovery=1:trace_gaps=1[a][b]' \
  -map '[a]' -map '[b]' -f null -
"$FF" -nostdin -i a.mkv -i b.mkv \
  -filter_complex '[0:v][1:v][0:a][1:a]avalign=regional_recovery=1:trace_gaps=1[a][b][l][r];[l]anullsink;[r]anullsink' \
  -map '[a]' -map '[b]' -f null -
python3 -B test_regional_bounds.py "$FF" "$CLI"
python3 -B test_file_recovery.py "$FF" "$CLI" --regional
```

| Rust CLI | FFmpeg option | Second candidate |
| --- | --- | --- |
| `--regional-recovery` | `framealign=regional_recovery=1` | Picture evidence only |
| `--regional-audio` | `avalign=regional_recovery=1` | Local audio fingerprints can redirect one guess |
| `--regional-clock` | `framealign=regional_recovery=2` | Assumes both effective presentation clocks share an origin |

The original two-guess search requires reciprocal visual confirmation and screens proposed additions for competing occurrences, compact changes and prior blend or color vetoes. A proposal from that search also needs nearby motion on the locked path, across quadrants or both chroma components. A directional residual check can withhold likely blended pictures. The initial map stays locked throughout the search. A separate final review can withhold existing pairs without filling their positions again. The option selects the full enhanced profile with relock. For conditional recovery, add `--file-recovery` and `:file_recovery=1` respectively. The log shows added and withheld counts (including `support_vetoes` and `phase_vetoes`), anchor count, mode and the final pair map. Inspect the CLI's `regional.added` array for individual additions. A match beyond the first-pass Hamming threshold is possible. See the [measurement and reproduction guide](https://github.com/groovybits/ffmpeg-phalign/blob/research/regional-checks/crate-test/MULTI.md).

The pinned Rust core also checks whether compression carried a patchy imprint between two independently supported exposures. On sparse initial maps it can retry after estimating a stable change in levels, a persistent border graphic or a centered horizontal crop. See the [normalization limits and evidence checks](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#automatic-picture-normalization-for-sparse-maps). This uses the same opt-in regional settings in the CLI and the graph. Both output pins still carry the original decoded samples. The filter can therefore pass a matched image with a graphic or changed levels to PSNR, SSIM or VMAF for measurement. Check the number and distribution of accepted pairs before reporting quality.

For a centered crop, the same Rust code can reconsider a motion warning at its original pair of indices. Both ends must agree on the crop. The matcher tests the common picture again for blends, repeated frames and moving color, then checks whether edge position and sharpness explain the remaining difference. A weak fit leaves the warning in place. This needs no new filter options or ABI changes. The corrected view is used only for matching.

The same opt-in path checks a second edge radius when both neighbors appear to contribute nearly equally. For a single gap, it can also test the two surviving pictures at its boundaries. It checks the intact neighbor, the opposite side of the splice and the frame found only on the longer deck separately. Both endpoints need reciprocal support, local anchors and enough detailed and smooth pixels in each quadrant. Small images such as 256×144 cannot use these additional tests. The matcher never fills the deletion with synthesized frames.

[Isolated timing conflicts](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#isolated-timing-conflicts) can withhold short, unsupported runs of three to seven pairs in regional mode. Both streams must consistently favor the same alternative relative time. These pictures are excluded from both outputs. They contribute to `detail_vetoes` in the filter and appear under `regional.time_conflicts` on the CLI. If no pairs survive, leave quality unscored. Rebuild with the pinned Rust library. No new filter option is needed.

The [same-deck replay check](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#when-a-gap-contains-a-replay) reviews an unmatched span with at least six excess pictures. A second disjoint run with matching motion can make an earlier pair unsuitable for unique-picture scoring. Rebuild with the pinned Rust core. The graph counts newly excluded pairs in `replay_vetoes`. Its two outputs omit them. The CLI gives their coordinates in `regional.repeat_gaps`. Inputs longer than 256 pictures skip this check.

The [recurring blend check](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#when-a-blend-recurs) reviews the remaining map after replay screening. A center must show a directional difference on its own and after accounting for both neighbors. The same Rust pass also checks recurring evidence in moving 16×16 tiles. A local pattern needs matching direction and enough motion across the full picture. A third view pools 2×2 cells into complete 4×4 blocks to reduce fine noise. It must agree with the whole picture on motion direction and center support. Each view must establish recurrence independently. If the direction of temporal smoothing conflicts with the loss of fine texture on at least two thirds of the supporting frames, the sequence alone cannot exclude any pairs. This protects some clean frames near encoder prediction boundaries. Seven observations can span one interruption. A weaker interior pair can also be withheld if it has its own whole-picture and regional evidence after removing each neighbor contribution separately. Strong observations must bracket it at the same spacing. It cannot help establish the pattern. A separate full-picture check looks for seven consistent increases in motion within ten slots. Low-motion observations can establish the rhythm. A quiet center can be withheld only with additional agreement across at least three active 16×16 tiles spanning multiple rows and columns. When both separate residual checks agree, one of the three tiles may have six levels of motion instead of eight. Two other full-motion observations still have to confirm the sequence. This uses the same 85-center limit. The CLI lists `regional.temporal_mixes`. The existing filter counters include them under initial or phase vetoes. Both output pins omit these pairs before any downstream quality filter. Very weak, irregular or heavily compressed blends can still reach scoring.

The [moving ticker check](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#when-a-moving-ticker-disagrees-with-the-program) reviews initial locks when a broad lower strip dominates motion in both short files. A conflicting program clock can remove a lock. No new frames are admitted by this check. The FFmpeg summary includes these conflicts in `detail_vetoes` to keep the same eight counters. The CLI reports their coordinates separately in `regional.ticker_conflicts`. Use the final map for scoring. A correct program time can still have different on-screen text.

A separate [program timing pass](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#recovering-program-time-above-different-tickers) can fill open positions with two different moving lower strips. It requires both halves of the upper picture to agree on the cut and on each individual match. Weak but consistent motion toward a neighboring frame can veto an addition. Within a continuous run the matcher also looks for the rounding step of a one-percent blend in the upper luma. Compression can hide that step, so weak blends can still pass. If motion points away from the suspected contributor, a second check fits both neighbors together and groups the residuals in 16×16 regions to check that the step is stable. This uses existing decoded neighbors and requires no GOP metadata. For weaker steps the same core tracks program patches in both temporal directions and tests whether the proposed blend survives correction for compression and edge sharpness. Two fits must support the same dominant neighbor over a broad enough area. This only reviews new program matches inside a continuous run, with no extra lookahead. This needs steady 16–128 frame excerpts, at least 128×96 pixels and a single internal deletion. Inspect the CLI's `regional.ticker_added` subset or the filter's combined `regional_added` count. Full-frame distances and both output pictures still include the graphics. The Rust library contains the entire change. Rebuild and relink the filter with the pinned revision.

The same Rust core reviews an already accepted endpoint before merging any program timing additions. A single deletion and automatic crop must be well supported. The full picture, detailed pixels and two opposite quadrants must identify the same contributing neighbor before the filter withholds a pair from downstream scoring. The test can miss blends when motion is confined to one part of the picture. The original pixels and timestamps of retained pairs stay intact. See the [decision rule](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#checking-previously-accepted-cut-endpoints).

Rebuild and relink FFmpeg with that static library to pick up the cadence checks. Both regional filters use the same Rust code as the standalone CLI. The build selects the eight-counter regional v2 interface with this core. The core still exports the seven-counter v1 entry point for older adapters. The filter switches are unchanged. Before an otherwise eligible pair is withheld, the matcher can check the motion in seven pictures between consistent locks, or test a stable 2:1 conversion against the fast pictures skipped during sampling. These checks do not run on a live input.

On the fixed 24 comparisons, the updated picture mode recovered 21 more eligible pairs. Assisted and shared-clock modes each recovered 27 more, including six at half rate. Each comparison counts once. The same-origin sources cannot establish a separate benefit from audio. Keep this disabled by default while partial blends and repeated pictures can still be accepted. The independent stress results and instructions are in the guide above.

The current Rust library also tracks color motion around a neighbor retained in a 3:2 conversion. With the rebuilt filters, six of seven such blended additions were withheld in assisted mode. Picture and shared-clock modes had each accepted only one of the seven and now withhold that one. These count as phase vetoes. The earlier 27 gains on the fixed assisted set remain intact. The CLI now uses a microsecond time base on its internal regional decode pipe for clips with fractional offsets.

After the search, the initial-pair review checks steady intervals for compact motion at three spatial scales. It needs seven pictures for a strong color imprint or thirteen for a faint imprint. Noisy neighbors cannot supply votes for the weak case. The new `initial_withheld` count in the graph log is separate from the addition vetoes. Match it to the CLI's `regional.initial_withheld` array. Look for `regional_motion` in `possible_mixtures` and `possible_mix` on both sides of each gap. All three regional modes use this check. It is disabled outside regional mode.

On the 16 cadence comparisons the original single-region check withheld 38 of 209 ineligible initial pairs and kept all 486 correct initial ones. On 24 separately generated comparisons the effect was smaller, four of 648. A retained pair can still contain a blend.

The current core adds a second check for dispersed motion. Each suspect match needs a majority of the seven centers to agree on the donor direction, channel test and source deck. The supporting locks must span both sides of the picture. This prevents an isolated warning from changing the map. Rebuild both binaries and relink the static library. The FFmpeg options and ABI are unchanged. The review follows at least three independent motion tracks in a 4×4 grid for up to three delivered pictures on each side of a first-pass match. It maps relative timestamps to the faster clock and inspects adjacent source pictures, including exposures skipped by the delivery. It requires consistent neighboring matches and never inserts replacement pairs.

On the same 24 comparisons this excluded 103 additional modified pairs, including 35 previously blocked by the timing check. Both filters and the CLI kept the earlier correct matches. The audio-assisted map still accepted 541 modified pairs. On 32 separately generated comparisons, the gain was 17 exclusions in just one delivery. These results describe the generated material. A clean transcode can also trigger a warning. Check coverage and inspect the gaps before interpreting VMAF.

Use equal even dimensions of at least 32, limited-range 8-bit YUV420p and increasing timestamps. Up to 2,048 frames and 134,217,728 decoded pixels per input are allowed. The filter buffers both video inputs and makes additional packed copies for the Rust pass. Use `-noauto_conversion_filters` for strict input-format checks. Otherwise FFmpeg may silently convert high-bit-depth or full-range video. For strict A/V graphs, explicitly convert the two audio inputs to 48 kHz mono float using `aresample` and `aformat`.

The A/V path requires at most 12 seconds of sound per side. The second example consumes the audio output internally. A constant sound offset can be unavailable across edits even when local anchors are useful. In this regional mode the graph can still emit verified pictures, reports unknown A/V offset and emits no PCM in that case. Directly mapping empty audio outputs to encoders can cause an EOF error. Keep the sinks when scoring pictures. Map audio separately only after confirming a reliable lag. Ordinary `audioalign` and nonregional `avalign` retain their original refusal behavior.

## Conditional file recovery

Use the matching [bridge.17 source](https://github.com/groovybits/framealign/tree/26c4d359c6f228cec0539eafc472d73630e3e8db) and this alpha.6 adapter. For two **completed local files** the following graph asks for one conditional search after a gap. It reuses prepared features without decoding either file again.

```sh
"$FF" -hide_banner -i reference.mp4 -i encode.mp4 \
  -filter_complex '[0:v][1:v]framealign=file_recovery=1:texture=1:blend_guard=1:context=1:guard_replays=1:guard_chroma=1[a][b]' \
  -map '[a]' -map '[b]' -f null -
python3 -B test_file_recovery.py "$FF" "$CLI"
```

This is an explicit file declaration because a filter cannot inspect the demuxer. Never set it for a pipe, playlist or live source. The option also works on the picture inputs of `avalign`. Set `file_recovery=0:relock=0` for local tracking or use only `relock=1` for the earlier unconditional index. The profile and [generated tests](test_file_recovery.py) apply to Rust-backed filters. Native `phalign` retains its own search. The batch limits below still apply.

[How the shared guard works](https://github.com/groovybits/framealign/blob/research/ffmpeg-bridge/CRATE.md#conditional-file-recovery) · [Two-candidate sound experiment](https://github.com/groovybits/ffmpeg-phalign/blob/main/crate-test/BETA-AV.md)

## Filter architecture

This branch adds an experimental `framealign` filter alongside native `phalign`. Both take two video inputs and emit two video outputs. The new filter uses the [same Rust engine as the standalone CLI](https://github.com/groovybits/framealign/blob/43bd22f5d0003c923c0f7919eaceef6b473cfd98/FFMPEG.md).

FFmpeg owns the decoded pictures. It sends 32 × 32 gray, Cb and Cr samples and original timestamps to Rust through a C interface. Rust returns a monotone list of matches and timing observations. FFmpeg passes the original matched pictures downstream. No subprocess, JSON exchange or second decoding pass is needed inside this filter.

**Batch prototype.** Both inputs must reach EOF before output starts. Each input is limited to 2,048 frames. Together they can contain at most 268,435,456 pixels. At 1080p, two equal inputs fit about 64 frames each. Exceeding a limit fails the run. The adapter accepts fixed-size limited-range 8-bit YUV420P. Normalize the sources first. Use matching sizes for quality filters. The bridge targets short tests on a local patched FFmpeg 9.0.1 build. Native PHAlign remains available for bounded look-ahead.

## Accuracy options

[AudioAlign and AVAlign](AUDIO.md) · Bridge.12 adds two audio outputs, acoustic anchors and relative A/V timing in separate filters. The video-only graph is unchanged.

[Testing the ends of blended runs](NEIGHBOR-PHASE.md) · An offline half-rate experiment checks the two neighboring exposures and measures how long a false warning can persist after an edit.

[Trace uncertain gaps](GAP-TRACE.md) · Bridge.11 adds `trace_gaps=1` for timing and cadence review. This leaves both output streams unchanged.

[Scoring a blended conversion](BLEND-METRICS.md) compares the same delivery against three references. It also tests color recovery when brightness repeats.

[Checking short gaps between anchors](GAP-ORDERS.md) tests whether both neighboring matches and the order of the intervening pictures establish identity. A single edited picture and its clean control produced identical H.264 video in one trial. The recovery test stays offline.

[Screen color timing conflicts](CHROMA-GUARD.md) · Bridge.10 adds the optional `guard_chroma=1` check before emitting matched pictures. It uses the same regional motion evidence as the CLI’s `--guard-chroma`.

[Independent chroma motion](CHROMA-MOTION.md) identifies timing conflicts when graphic colors change under steady luma. The diagnostic also exposes a failure on weak mixtures and a limit with only one moving color plane.

[Whole frames, local motion and YUV](REGION-FUSION.md) tests combining ranks and checking color when adjacent source frames have identical luma.

[Regional fingerprints](REGIONS.md) compare halves, quadrants, broadcast boxes and motion-selected areas on unresolved frames. The diagnostic keeps proposals separate from the scored map.

[Recovering frames near the end of a clip](TAIL-PROBE.md) tests a one-sided motion check. Six small edits disappeared entirely on decoding. Larger blends also fooled the check, so it remains outside scoring.

[Testing for a local delay](LOCAL-DELAY.md) uses neighboring frames to predict luma and chroma differences. See the results on blends, restarts and fresh footage before interpreting a warning.

[Two clocks in one picture](TWO-CLOCKS.md) documents false matches when graphics and the background update at different rates. The local motion check remains an experiment.

[Replay screening](REPLAYS.md) · Enable `guard_replays=1` with bridge.9 to withhold ambiguous pairs before sending pictures downstream. The option is off by default. The earlier scene-only build used Rust revision `2babddc4444146a2c67f782b36a7a01033057fb1`.

[Shot and repeat study](SCENES.md) · Enable `scenes=1` with bridge.8 to mark recurring shots and inspect possible extra segments. This preserves the frame map.

See [the accuracy comparison](ACCURACY.md) for the experimental `texture` and `blend_guard` settings. Both default to off. The [before and after experiment](CONTEXT.md) adds an independent optional context pass. It reviews weak blends against surrounding motion and attempts to recover individual ambiguous pictures between verified matches.

The [neighboring exposure test](EXPOSURE.md) adds a final check to the same context option. The paired build below includes that check. For the previous context measurements, use Rust revision `e794deb38888f806d0c6c35a91402205421cfd00`.

The [small-region study](SPARSE.md) adds a second check under the context option in bridge.5. It also tests BT.709 thumbnail conversion in the adapter. For the earlier [bridge.4 exposure study](EXPOSURE.md), use Rust revision `e60505e6440f8f7fab278726466e25d9b87f99ba` and adapter revision `05ab6fb820fe2d04331a8bdc9d56bc983020feab`.

The [short hold and skip tests](EXCURSION.md) exercise a final context check in bridge.6. For the bridge.5 results use Rust revision `c46df51146070f40aafa4dcf42965feb8c00ad83` and adapter revision `f34b1c6a36cdf40c12db9820516f5b7e918d6871`.

The [sequence recovery tests](SEQUENCE.md) compare bridge.7 with bridge.6 on compressed interruptions and replays. Both changes live in Rust. Rebuild the filter to pick them up. For bridge.6 use Rust revision `ad7ccc64f85477c69cb983ea6348d89f459e7707` and adapter revision `dff21f96d9a4e401f22357db84f49030d4476e78`.

[After a blend](TAIL-CONTEXT.md), the same eleven decoded frames can have different match decisions when only their preceding pictures change. The study includes native PHAlign, PSNR and SSIM checks.

[Varying blend strength and compression independently](BLEND-GRID.md) reversed which of two blend levels the matcher accepted more often. The 48-encode check uses the same clean positions for all conditions.

[A blend that starts again](RESTART.md) exposed eleven new false matches in a proposed fix. We rejected it. The same study adds even and odd frame controls for sequence recovery.

[When compression erases a difference](RESIDUAL.md) compares clean and blended pictures across a whole decoded clip. It includes counterexamples to a proposed three-picture recovery rule.

[Regional motion checks](TILE-MOTION.md) test warnings over several frames, including two lossy streams, changing cadence and a 28-picture gap.

[Searching both sampling phases](STRIDE.md) improves the timing search in two-to-one clips. Blended controls rule out directly accepting the extra pairs.

[A nine-group timing window](PHASE-WINDOW.md) compares the surviving phase at actual 60/30 timestamps. The Rust diagnostic leaves frame maps unchanged.

[Frame rate and depth changes](SAMPLE-RELATIONS.md) traces individual skips and repeats through a 10-bit to 8-bit conversion. A separate optional test checks Rust fingerprints against OpenCV.

[A missing frame or a hold?](CUT-BOUNDARY.md) tests the position and length of skips between observed matches. The timing probe leaves quality scoring untouched.

[Missing pictures mixed with a hold](COMPOUND.md) compares two possible edit orders in a bounded Rust timing diagnostic.

## Reproduce the build

The scripts were tested on Apple silicon with Rust, Python 3.10 or newer, NumPy, Make, a C compiler and a separate FFmpeg with FFV1, testsrc2 and libx264. From this branch of ffmpeg-phalign, use a new folder for each checkout.

```sh
git clone --branch research/ffmpeg-bridge https://github.com/groovybits/framealign.git ../framealign-core
git -C ../framealign-core switch --detach 43bd22f5d0003c923c0f7919eaceef6b473cfd98
cargo build --manifest-path ../framealign-core/Cargo.toml --offline --locked --release
sh build-bridge.sh ../framealign-core
```

The script verifies the FFmpeg source archive and prints the path to an isolated executable. Set `FF` to that path. With libvmaf and pkg-config installed, add `--enable-libvmaf --enable-filter=libvmaf` to the build command for VMAF. No install step runs.

```sh
CLI=../framealign-core/target/release/framealign
python3 ../framealign-core/motion.py "$CLI" --generate demo
"$FF" -i demo/reference.mkv -i demo/edited.mp4 \
  -filter_complex '[0:v][1:v]framealign=relock=1[r][c];[r]split[r1][r2];[c]split[c1][c2];[c1][r1]psnr=stats_file=psnr.txt[p];[c2][r2]ssim=stats_file=ssim.txt[s]' \
  -map '[p]' -map '[s]' -f null -
python3 test_bridge.py "$FF" "$CLI"
```

For side-by-side playback replace the graph with `[0:v][1:v]framealign=relock=1[r][c];[r][c]hstack[v]` and map `[v]` into a suitable video encoder. Output PTS counts pairs at the reference rate. Each output carries `lavfi.phalign.` metadata for the pair number, indices, distance, input PTS, input microseconds, reference and candidate steps, and step run. The original clocks govern cadence evidence. The common output clock is for analysis and does not preserve audio sync.

## Distant sequence recovery and sampling

Use `framealign=relock=1` or the CLI's `--relock` to enable distant search hints. The remaining Rust options for the equivalent profile are `--phash mean64 --temporal --sadd --check-mixes --recover-overlays`. A run of four strong matches can move the search center. Ambiguous and modified frames still have to pass the same checks. Clock agreement describes a pattern and cannot authorize a pair.

| Generated fixture | Recovery off | Recovery on | Eligible |
| --- | ---: | ---: | ---: |
| 24-frame insertion | 120 | 120 | 120 |
| 144-frame insertion | 40 | 120 | 120 |
| 1,200-frame insertion, FFV1 | 40 | 120 | 120 |
| 1,200-frame insertion, H.264 | 40 | 120 | 120 |
| 600-frame leading offset | 0 | 120 | 120 |
| 59.94 to 29.97 fps | 60 | 60 | 60 |
| 60 to 24 fps | 48 | 48 | 48 |
| 24 to 30 fps with repeated exposures | 72 | 72 | 72 |
| Sampling change halfway through | 90 | 90 | 90 |
| Even versus odd and unrelated controls | 0 | 0 | 0 |
| **Total** | **510** | **870** | **870** |

The 11 cases ran in both directions. No incorrect pairs or duplicate identities were accepted in this set. Index spans were 2 to 1, 5 to 2 and 4 to 5 in the three rate conversions. The 24 to 30 test excludes identities occurring more than once. The change halfway through drops every other source picture while keeping the output frame rate fixed.

## Broader comparison

```sh
git clone --branch research/phase-check https://github.com/groovybits/framealign.git ../generated-cases
git -C ../generated-cases switch --detach 778bdc4cd7fa1faefe0e7a07e7598dfe0fcca8cf
python3 test_parity.py "$FF" "$CLI" ../generated-cases --json new-results.json
```

The phase branch supplies generated inputs only. The optional phase veto in draft PR #1 is separate from this experiment. [Recorded results](parity.json) cover 54 cases with edits, blends, overlays, heavy compression and negative controls. Each direction is checked and the forward mapping is counted once.

| Path | Correct of 3,359 | Missed | False accepts |
| --- | ---: | ---: | ---: |
| Native PHAlign, window 8 and SADD | 2,406 | 953 | 210 |
| Native PHAlign, window 32 and SADD | 2,659 | 700 | 208 |
| Standalone Rust and in-process Rust filter | 2,673 | 686 | 99 |

The CLI and filter agreed on every accepted index, distance and timing step. Both reproduced the same mistakes. In one 24-case subset native PHAlign recovered 719 true pairs and Rust recovered 702. The native window of 32 also accepted 85 wrong pairs in that subset, versus 51 for Rust. This test compares complete configurations, including their different search horizons, hash thresholds and buffering.

In the 119-pair edit demo, the filter drove PSNR, SSIM and VMAF in one graph. The PSNR and SSIM records matched the two-pass helper byte for byte. Accurate metric calculation still requires correct input pairs.

## Next engineering steps

Track compact features in a rolling history and limit the number of retained full frames. Define a delay budget for live output and explicit gaps for expired frames. Verify timestamps, variable frame rates, partial final runs, repeated graphics, ambiguous cuts, telecine, interlaced sources and mixed resolutions before broader use. Keep the original per-input clocks and the pair clock separate.

## Experimental 4:5 repeats

Rebuild with the Rust revision pinned above. On completed inputs up to 2,048 frames each, enable `cadence_recovery=1` to check ambiguous one-to-two gaps in either order. This turns on enhanced tracking. Use the same recovery mode on both paths.

```sh
FRAMEALIGN_FFMPEG="$FF" "$CLI" --cadence-recovery --file-recovery a.mp4 b.mp4
"$FF" -nostdin -i a.mp4 -i b.mp4 \
  -filter_complex '[0:v][1:v]framealign=cadence_recovery=1:file_recovery=1[a][b]' \
  -map '[a]' -map '[b]' -f null -
```

The [shared pass](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#recovering-one-picture-from-two-repeated-deliveries) uses repeated spacing, source clocks, both delivery pictures and their neighbors. The first qualifying copy represents its source once. The other copy remains unscored. Inspect the CLI field `cadence_added` and the filter pair log. Existing regional counters describe the earlier regional pass only. Missing anchors, motion or clock evidence can leave real repeats unmatched. No change to the native `phalign` filter or default behavior.

## Low-motion 4:5 recovery

Rebuild with the pinned Rust commit. On short completed clips, enabling both regional and cadence recovery also checks for a first match when the original map contains only ambiguity. [The shared search](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/CRATE.md#starting-without-a-lock-on-low-motion-45-footage) uses five consecutive source pictures and full-resolution evidence. If a weak outer thumbnail vote blocks the first pass, all five positions can be checked against adjacent originals using the full YUV pictures. This fallback also checks the strength and direction of motion across the sequence. Earlier locks stay untouched. The native `phalign` filter is separate.

```sh
FRAMEALIGN_FFMPEG="$FF" "$CLI" --regional-recovery --cadence-recovery --file-recovery --trace-gaps a.mp4 b.mp4
"$FF" -nostdin -i a.mp4 -i b.mp4 \
  -filter_complex '[0:v][1:v]framealign=regional_recovery=1:cadence_recovery=1:file_recovery=1:trace_gaps=1[a][b]' \
  -map '[a]' -map '[b]' -f null -
```

Read `pair=` lines for quality measurements and `gap_hint` lines for unscored suggestions. A timing estimate can point to a blend. The latter rows have `scored=0` and produce no output frame. CLI exit code 2 means no scored pairs even if suggestions exist.
