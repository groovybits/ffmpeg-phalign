# The boundary between two comparisons can hide matching pictures

Christi Kennedy · Ensomnia Labs · Beta 7 experiment · December 22, 2026

[Measurements](bounded-results.json) · [Window retry](bridge.mjs) · [Capture limits](bounded.mjs) · [Browser test](bounded-proof.cjs) · [Native test](native-window.py) · [Fixed benchmark](../beta6/RESULTS.md)

On one generated pair of portrait files, the browser captured all 2,938 pictures but the first matching pass left 159 unique targets unanswered in one direction and 168 in the other. The holes repeated every 236 pictures. Rerunning the matcher locally on the two sides of each hole recovered every eligible target in both directions.

This is a test of the player’s window selection. The browser test injects the experiment into an isolated page. It uses the existing Rust WebAssembly matcher. The web player, native executables, Mac app and fixed 386 comparisons are unchanged.

## One pair of full files

A has 1,439 pictures over about 24 seconds. B has 1,499 over about 25 seconds. Both run at 60000/1001 fps with 270 × 480 AVC video and AAC audio. A visible 11-bit number identifies each original picture. B begins with 60 additional copies of the first picture. We exclude the entire repeated zero group, leaving **1,438** unique pairs. The experiment uses pictures only. The number strip is visible to the matcher, so this is an easier source than ordinary footage. Only the verifier reads the numbers as identities.

| Desktop engine | A → B before | A → B after | B → A before | B → A after | Incorrect / lost / ambiguous accepted |
| --- | ---: | ---: | ---: | ---: | ---: |
| Firefox 153 | 1,279 | 1,438 | 1,270 | 1,438 | 0 / 0 / 0 |
| WebKit 26.5 | 1,279 | 1,438 | 1,270 | 1,438 | 0 / 0 / 0 |
| Chrome 159 | 1,279 | 1,438 | 1,270 | 1,438 | 0 / 0 / 0 |

All six comparisons used the same footage. Each before/after comparison used the same captured pixels and original presentation times. FFmpeg decoded the numbers independently. FFprobe supplied the time of every picture. The test checks both decks against these records before scoring CSV rows. It checks order, uniqueness, time differences, warning columns and the preservation of every prior pair and distance.

## Where the holes came from

The [player](https://github.com/groovybits/videobench/blob/c547641a537dad6eb210f21b3f7385951354df0b/lab/videobench/bench.js) compares up to 300 pictures at a time. Consecutive windows overlap by 64. Each side of a boundary gets 32 pictures of context. With a 60-picture delay, a partner can sit 28 pictures beyond that allowance.

* A → B missed five groups of 28, starting at zero-based positions 240, 476, 712, 948 and 1,184, plus 19 at the end. Retrying just the interior gaps reached 1,419. Rechecking the equal-length tails found the last 19.
* B → A missed six groups of 28, starting at 268, 504, 740, 976, 1,212 and 1,448. All six were internal.

The retry requires 16 consecutive already matched pairs on each side, or 16 before a tail that ends together on both decks. The two holes must be equal in length. Times must increase, follow a regular grid and retain a fixed offset within a microsecond. Interrupted samples disqualify the retry. There is no leading extension.

At most 300 pictures per side go back through the existing matcher, rebased locally for that call. Both orders must match every picture, including the context, one to one with identical distances. Otherwise the original hole stays open. Original samples, accepted rows and source times are preserved. The timing rule alone cannot create a pair.

## Controls for real edits

On each engine, in each direction, the late four-second excerpts gave 240/240 on the uncut pair and 228/228 on a version with 12 pictures removed. The break remained in the source map. Unrelated content produced zero pairs and no quality score.

For an additional challenge we withheld ten accepted rows in the middle of a 96-picture excerpt and then at its end. We kept the clocks unchanged. For both positions the original pictures recovered ten rows, a held frame recovered zero, and a replacement from 90 pictures later recovered zero. Both directions exercised the actual matcher. These challenges reuse the same source. More types of cuts, small repeated movements and less distinctive content still need independent tests.

## Bounded direct capture

The narrow [fixture reader](clock.mjs) handles generated unfragmented AVC. It checks the movie header and table sizes before allocating the sample index. The experiment caps the file at 256 MiB, movie box at 8 MiB and table at 65,536 video samples. Before opening a decoder, the window planner checks up to 4,096 retained pictures, 600 preroll packets, a 4,696-packet span, 32 MiB of compressed input and 8 MiB across the largest 24 packets in that span. Looking at the largest packets covers reordering. Cancellation propagates. An error discards the entire batch.

* The default 180 × 320 portrait grid exceeded the 64 MiB retained RGBA allowance for full A. The reader declined after 36,249 bytes of index reads, with zero decoder opens. A separate forced projection error and cancellation each stopped at picture three and closed the decoder.
* The full-file experiment explicitly reduces spatial resolution to retain every picture. A used 80 × 144 and 66,309,120 bytes, B used 79 × 141 and 66,789,444 bytes. The player resizes both previews to a common grid before matching. The four-second views kept 180 × 320.
* These are per-deck application budgets. They do not measure decoder, browser, canvas or graphics memory. This reader is for controlled inputs only. A production demuxer, physical iPhone Safari, packaged app tests and broader media validation remain open.
* In an earlier WebKit run the full capture fell back to seeking before either direct batch returned. With progress reported on each projection, both WebKit decks took more than 2.5 seconds each and passed in both orders. The original cause remains unconfirmed. No timeout was disabled.

## Restart after a failed direct pass

A declined direct pass closes its decoder, abandons partial samples and switches that deck to a new media element for this job only. A cancelled job stays cancelled. We compared two ordinary playback exports against fresh fallback exports from the same files. The first control has two video tracks. The second throws while painting picture three. Each control uses the player's identical-file shortcut, so these are capture checks. The test verifies the 32 timestamps against FFprobe and identifies the 32 pictures by comparison with independent FFmpeg tiles.

| Engine | Two tracks, identical CSV | Interrupted projection, identical CSV | Pictures and times on each of four exports |
| --- | --- | --- | --- |
| Firefox | Yes | Yes | 32/32 |
| Chrome | Yes | Yes | 32/32 |
| WebKit | **No** | Yes | 32/32 |

The first WebKit ordinary export marked both decks with a capture warning. The two-track fallback did not. We leave the warning and the strict failing assertion in place. These results are separate from the [earlier Firefox runs](https://github.com/groovybits/videobench/blob/c547641a537dad6eb210f21b3f7385951354df0b/tests/ui/CAPTURE.md#firefox-capture-warning-checks).

### Does starting the replay immediately help?

We traced one WebKit run per strategy. The normal quarter-speed replay waits briefly for the opening picture. The other starts immediately. Both strategies produced matching CSV files with warnings. All 16 playback passes across the two strategies reported 33 total frames, 32 presentations, 32 retained pictures, zero dropped frames and no missed callbacks. Every exported picture matched its expected source. The change did not explain the excess count. Equal warnings alone do not establish a fix. The earlier failure remains in the measurements under `browsers.webkit.fallback`, with the later traces under `webkitReplay`.

## Native Rust and FFmpeg

The same late views gave 240/240 and 228/228 through the [Rust CLI](https://github.com/groovybits/framealign/tree/26c4d359c6f228cec0539eafc472d73630e3e8db) and [Rust-backed FFmpeg filter](https://github.com/groovybits/ffmpeg-phalign/tree/2442306b5dff2970d1e633453662194e479d0568), in both directions. The unrelated clip produced zero. Maximum distances were 0 and 2 respectively. The [shared checker](../cadence-repeat/outputs.py) verifies the ordered CLI map and distances against the filter log and checks SHA-256 hashes of both decoded output streams against the selected inputs.

The entire pair exceeds the [regional pixel limit](https://github.com/groovybits/framealign/blob/26c4d359c6f228cec0539eafc472d73630e3e8db/regional.rs#L25) per deck and the [FFmpeg storage limit](https://github.com/groovybits/ffmpeg-phalign/blob/2442306b5dff2970d1e633453662194e479d0568/vf_framealign.c#L32) across decks. Initial whole-file attempts stopped at the regional check and, with regional recovery off, the FFmpeg filter. Neither limit was increased.

The native walk is an external test harness. It selects the same start indices on both decks, without the known delay. It uses windows of up to 768 pictures and a 96-picture margin on each interior edge. The left deck owns the middle of each window. Three windows starting at 0, 576 and 1,152 gave **1,438/1,438** unique pairs in each order, with identical distances and no accepted repeated zero, crossing, duplicate or wrong pair. The largest distance was 1. This establishes the result for an overlapping offline walk, with no claim of whole-file support in one command.

The harness checks that rebased YUV4MPEG excerpts preserve every decoded pixel and the 60000/1001 period. It maps decisions back to original source indices and verifies the 1,001,000 μs offset from FFprobe times. The constant-rate rebasing used here would be inappropriate for variable-rate sources.

## Reproduce

Use a clean [pinned VideoBench checkout](https://github.com/groovybits/videobench/tree/c547641a537dad6eb210f21b3f7385951354df0b) as BENCH and the [paired Beta 6 executables](../beta6/RESULTS.md) as CLI and FILTER_FFMPEG. Use FFmpeg and FFprobe 9.0.1 with libx264, AAC and the standard filters on PATH. The native harness needs Python 3, Node and temporary storage for raw excerpts. The browser test uses Node 24, Playwright 1.62.1 resolvable from the checkout and AVC-capable local browsers. Set CHROME_PATH for the Chromium test if needed. Run from this directory.

```sh
node budget-test.mjs
node bridge-test.mjs
python3 -IB native-window.py "$BENCH" "$CLI" "$FILTER_FFMPEG" windows
python3 -IB native-window.py "$BENCH" "$CLI" "$FILTER_FFMPEG" walk
node bounded-proof.cjs "$BENCH"
VIDEOBENCH_FIREFOX=1 node bounded-proof.cjs "$BENCH"
VIDEOBENCH_WEBKIT=1 node bounded-proof.cjs "$BENCH"
node bounded-proof.cjs "$BENCH" --fallback
VIDEOBENCH_FIREFOX=1 node bounded-proof.cjs "$BENCH" --fallback
VIDEOBENCH_WEBKIT=1 node bounded-proof.cjs "$BENCH" --fallback
VIDEOBENCH_WEBKIT=1 node bounded-proof.cjs "$BENCH" --immediate-retry
```

Each run generates its own synthetic files. Packet counts in flight, exact byte sizes, browser scheduling and raw frame counters can vary. The fallback commands print their measurements before failing on unequal exports. The optional immediate retry changes only the start of an existing quarter-speed retry. The same acceptance rules apply.

## Discard callbacks from an abandoned decoder

On December 22 the fourth Firefox retry run recorded **40 projected, 7 discarded, 32 committed** after one intentionally shortened packet. All 40 delivered frames were released. All 32 retained picture IDs and timestamps were right. The retry had still touched the drawing surface once more than allowed. We kept the strict requirement that projected minus discarded must equal the 32 expected pictures. The observation alone does not identify the order of native callbacks.

The [lifecycle test](late-output.test.mjs) reproduces two possible orderings. The first attempt loses a packet while an earlier output is pending. That output arrives either inside close or after a fresh decode begins. The prior implementation called the projection function in both cases. Now each attempt becomes inactive before closing the decoder. A late output still closes its VideoFrame exactly once and cannot draw or add a sample. The fresh attempt must project all three simulated pictures in order.

```sh
node --test late-output.test.mjs budget-test.mjs bridge-test.mjs
```

Both injected schedules failed before the change and passed afterward. This is a change to the isolated reader. The shared Rust engine, accepted-pair policy and historical capture results are unchanged. The older published experiments used the previous reader hash recorded with their results.
