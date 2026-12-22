# Cancelling a stalled seek and checking the picture at a cut

Christi Kennedy · Ensomnia Labs · Beta 7 research · December 22, 2026

[Measurements](output-results.json) · [Reader](clock.mjs) · [Cancellation test](cancel.cjs) · [Edit controls](edge-control.cjs)

## A cancelled job could wait for a read

The previous reader checked the cancellation signal before and after each file read. If a read stopped returning data, the second check could never run. In Chrome the previous reader stayed blocked until the two-second test watchdog released the withheld index result. In the deterministic tests both the index and packet reads waited past cancellation. A decoder error during the pending packet read also failed to release the caller.

The reader now lets cancellation, a decoder error or a deadline end the pending operation. One interrupt handler serves the current wait. The index and decoder have separate 20-second deadlines. Any late result is ignored and a late rejection is observed. The underlying browser file read may still finish. A timer cannot interrupt synchronous work or a suspended event loop.

The [17 new checks](output-budget.test.mjs) passed, up from 5 on [the previous reader](https://github.com/groovybits/ffmpeg-phalign/blob/33311c83a05a63140611ca04c9b0b2d0ed64d7aa/benchmark/experiments/beta7/clock.mjs). These inject the order of events, including timeout, without waiting for a physical disk failure. The existing late-output, queue and window checks also passed.

| Desktop engine | Cancelled before release of the held operation | Successful retries | Pictures and times per retry | Decoders closed | Output frames closed |
|---|---:|---:|---:|---:|---:|
| Chrome 159 | 3/3 | 7/7 | 90/90 | 13/13 | 5,758/5,758 |
| Firefox 153 | 3/3 | 7/7 | 90/90 | 13/13 | 5,680/5,680 |
| WebKit 26.5 | 3/3 | 7/7 | 90/90 | 13/13 | 5,757/5,757 |

Each engine repeated the [four earlier interruptions](README.md#cancel-and-retry-a-seek) and three new trials. We held completion of the first index read, a packet read during preroll and a decoder flush. A watchdog released the resource if cancellation stalled. Each interruption had to unwind first, leave no live decoder, and allow a new seek to seconds 125–128 of a 130-second file. The index cancellation happens before a decoder exists. Output counts can vary with scheduling. The 21 retries all cover the same 90 pictures.

## Check the geometry and timestamp of every output

Only timestamps with packets currently in the decoder are eligible. Each output removes one timestamp, including pictures from before the requested start. No more than 24 are outstanding. In the old counter, a duplicate outside the window could cancel out a missing preroll picture. One injected test demonstrated that failure. A duplicate now stops the attempt. Reordered packets with valid presentation order pass.

The fixture requires stable square-pixel video. Before drawing, the reader checks the actual visible crop and display size against the track, allowing AVC padding up to the next 16-pixel boundary. A mismatch ends the attempt without handing off a partial batch. This check is **after decode**. It cannot bound a codec's internal allocations, validate arbitrary bitstreams or establish safety for public uploads.

Chrome, Firefox and desktop WebKit each kept the following results on generated media.

* 1,680/1,680 numbered pictures and times across the MOV, 59.94 fps and variable-rate examples. Three rotated excerpts retained 180/180 more observations of the same material.
* 47/47 pairs in both orders after deleting picture 15. The installed Beta 6 Rust CLI and Rust-backed FFmpeg filter separately returned that same edit map. Both FFmpeg outputs were checked against the original decoded YUV pictures.
* On the late 59.94 fps phone samples, 240/240, then 228/228 across a twelve-picture deletion, with zero unrelated pairs. The two full files retained 1,438/1,438 unique pairs each way, with no wrong, ambiguous or lost pairs. This repeats the [bounded window experiment](BOUNDED.md). No physical phone was involved.

## Independent endpoint controls

We isolated the [proposed endpoint retry](https://github.com/groovybits/videobench/blob/f541eadc74e75be3983875ac0cde9ff931657a77/tests/ui/edge-retry.mjs) from upstream capture. FFmpeg generated an unnumbered 160 × 90 test pattern at 24 fps. A 45-picture source and a 33-picture edit were encoded separately at AVC CRF 14 and 25, GOP 24 with two B-frames. FFprobe checked both presentation clocks. The browser received decoded pixels and timestamps. The source map stayed in the test runner.

The harness tells the matcher where to look by selecting two flanks of 16 pairs. The Rust WebAssembly matcher has to confirm both flanks. Then the retry considers a single picture opposite thirteen. It receives no expected center index.

| Control | Expected result | All three engines in both orders |
|---|---|---|
| Retain first or last picture | Source 16 or 28 | 2/2 correct |
| Only a 12 × 12 patch moves on a held background | Source 16 or 28 | 2/2 correct |
| First and last are identical, or all thirteen repeat | Leave unresolved | Both withheld |
| One clock jumps by three frames | Leave unresolved | Withheld |
| Different center from outside the reference span | Leave unresolved | Withheld |

The four recovered pairs had distances 1, 0, 0 and 1 in table order. No earlier row was lost. The clock-step example does have a corresponding picture. It remains unscored under the continuous-clock requirement. No withheld control earns a recovered pair. These eight trials test a deliberately opened gap with established flanks. They do not measure how often an end-to-end matcher finds that gap on a real broadcast.

## Reproduce

Use the [browser setup](README.md#reproduce) and a Python 3 environment with the benchmark dependencies. Run from this directory. Set V6, V7 and EDGE to clean VideoBench exports at the following revisions, and NATIVE_BUILD to a directory with the paired [Beta 6 tools](../beta6/RESULTS.md) named framealign and ffmpeg. The normal FFmpeg with libx264 and FFprobe remain on PATH.

| Variable | VideoBench revision | Purpose |
|---|---|---|
| V6 | c2629dee1ea00d7d1cc00afb63e7df804eb448a1 | Released matcher and packer |
| V7 | c547641a537dad6eb210f21b3f7385951354df0b | Bounded capture harness |
| EDGE | f541eadc74e75be3983875ac0cde9ff931657a77 | Edit retry |

```sh
set -e
out=$(mktemp -d)
unset VIDEOBENCH_WEBKIT VIDEOBENCH_FIREFOX
node --test output-budget.test.mjs late-output.test.mjs budget-test.mjs bridge-test.mjs
node cancel.cjs > "$out/seek.json"
NATIVE_BUILD="$NATIVE_BUILD" node prove.cjs "$V6" > "$out/identity.json"
node bounded-proof.cjs "$V7" > "$out/chrome.json"
VIDEOBENCH_FIREFOX=1 node bounded-proof.cjs "$V7" > "$out/firefox.json"
VIDEOBENCH_WEBKIT=1 node bounded-proof.cjs "$V7" > "$out/webkit.json"
node edge-control.cjs "$EDGE" > "$out/control.json"
VIDEOBENCH_FIREFOX=1 node edge-control.cjs "$EDGE" > "$out/control-firefox.json"
VIDEOBENCH_WEBKIT=1 node edge-control.cjs "$EDGE" > "$out/control-webkit.json"
python3 -IB summarize-output.py "$out" > "$out/summary.json"
```

For the earlier failure, export clock.mjs from 33311c83a05a63140611ca04c9b0b2d0ed64d7aa beside a copy of output-budget.test.mjs in a separate directory. Run the new tests there. From this checkout pass the previous module path as the first argument to cancel.cjs and chromium as the second. The expected assertion is that the index was still waiting.

The VideoBench development tests at EDGE pin the previous reader. Use that previous revision when running those unmodified tests. The new reader is confined to this research directory. No change to the player, the native executables, or the fixed 386 comparisons is claimed.
