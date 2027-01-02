# FFmpeg filter review builds

These are independent development checkpoints for FFmpeg
[483ff23a6](https://github.com/FFmpeg/FFmpeg/commit/483ff23a6e4ae20cea450994f62a01dbb05790c9).
Neither has been submitted to FFmpeg. Use a separate clean worktree for each.

- **phalign** compares two decoded streams by content in a single pass.
  It keeps a sliding window and emits reference and candidate pictures on
  a common analysis timeline. The patch adds one C filter, documentation
  and two generated FATE cases. There is no external matching library.
- **framealign** uses the optional libframealign 1.1.0 batch interface.
  It retains decoded frames until the inputs end. This snapshot predates
  the configurable buffer in the separate project build.
- When picture correspondence is already known, FFmpeg's
  [fsync](https://ffmpeg.org/ffmpeg-filters.html#fsync) can replay a map.
  Use that route when a first pass is practical.

## Reproduce the C build

From this directory, set FF to an existing FFmpeg source repository.
The commands create a disposable checkout and a separate build directory.

```sh
set -eu
here=$PWD
base=483ff23a6e4ae20cea450994f62a01dbb05790c9
tmp=$(mktemp -d)
git -C "$FF" worktree add --detach "$tmp/src" "$base"
sh "$here/prepare.sh" phalign "$tmp/src"
git -C "$tmp/src" diff --cached > "$tmp/review.diff"
mkdir "$tmp/build"
cd "$tmp/build"
sh "$here/phalign/configure-minimal.sh" "$tmp/src"
make -j8 ffmpeg ffprobe
make fate-filter-phalign-missing fate-filter-phalign-flat
make -j8 fate
python3 "$here/phalign/native_check.py" "$PWD/ffmpeg"
```

The preparation script checks the base and the resulting Git tree.
The stored patch files omit context. Use the generated review.diff for
human inspection. Run the optional framealign example in a different
worktree with the library installed and visible to pkg-config. Select
`framealign` in prepare.sh and use the corresponding configure-minimal.sh
and check.py. See the [library setup](../README.md).

## Coverage check

Run `python3 "$here/phalign/matrix.py" "$PWD/ffmpeg"` separately for
12 concurrent generated comparisons. This is a strict coverage diagnostic.
Each case drops picture 100 from one of two 300-picture inputs. The columns
show dimensions, pixel format, drop side, number of pairs, unexpected pairs,
up to six missing pairs, unequal pairs and full success.

The revised macOS arm64 C build passed 432 enabled FATE tests in the
minimal configuration, including both new tests. All 12 generated cases
recovered all 299 expected pairs in order with equal pixels. These are
controlled tests of the specified content and drop, without external samples.
They do not establish the cause of missing pictures in a recording.

Earlier builds held three pictures in addition to the requested window.
The 1080p 10-bit 4:2:2 cases each omitted pictures 45 through 48. At picture
45 the next accepted anchor was four pictures ahead on both inputs. The
byte-for-byte recovery check needed 12 pictures and the queues held 11.
This revision reserves one additional decoded picture per input. It keeps
the 1–32 search window, default of 8 and acceptance checks unchanged.
Allow for an extra frame of startup latency and storage on each input.

For the end-of-stream check, run `python3 "$here/phalign/flow.py" "$PWD/ffmpeg"`.
Twelve graphs alternate the shorter input and the trimmed output. They
include an empty input, an unbounded source and unequal finite durations.
All twelve exited with the expected picture counts on macOS arm64.
The other output drains to a sink. This does not test an indefinitely
stalled consumer.

## Output queue check

After the static build, run the following command from the build directory.

```sh
sh "$here/phalign/phalign_pull.sh" "$tmp/src" "$PWD"
```

Use this probe with the pinned FFmpeg source. It uses the public libavfilter
API and two independent sinks. It reads just one side, then checks the
unread queue without requesting any new pictures. Finally it drains both
outputs and verifies the timestamps and pair labels. It repeats with the
roles reversed. Each direction has a 15 second timeout.

With 48 pictures per side on macOS arm64, leaving a sink open but unread
queued all 48 pictures there. Both sinks drained in order. This backlog
is separate from the filter's search window. Applications should read
both outputs as the graph advances.

With a graph limit of 12 buffered video frames, alternating reads completed
all 48 pairs. Pulling only one output triggered the graph limit after 11
pictures. FFmpeg reported a queue capacity error. This is an expected
failure of the deliberately unbalanced test. The graph limit counts frames
across links. It cannot bound total process memory or resume an aborted job.

On the revised filter, a second arm64 macOS build with wider filter
selection, network disabled and automatic dependency detection disabled
passed both filter-specific FATE tests, the 12 end-of-stream cases and
all 12 dropped-picture cases.

A clean minimal build on Debian arm64 with GCC 14.2.0 passed all 432
enabled FATE tests. The 12 end-of-stream cases exited with the expected
counts. The dropped-picture matrix returned all 299 expected pairs per
case, in order with equal pixels, including 1080p 10-bit 4:2:2 in both
directions. A second Linux build with the wider built-in selection
also passed both targeted FATE tests, the end-of-stream checks and the
12 dropped-picture cases. Both wider builds used the same configuration
flags, with automatic dependency detection and networking disabled.
These are generated inputs on the pinned revision above.

## Resident memory and coverage

On macOS, run `python3 "$here/phalign/memory.py" "$PWD/ffmpeg"` to check
12 balanced graphs in parallel. This uses the BSD time utility. The columns
are size, pixel format, window, emitted pairs and process peak RSS in MiB.
The inputs split one generated source and may share underlying buffers.
These figures include the entire process. The test verifies that all pairs
it sees use the same source index and have equal pixels. Inspect the pair
count separately for omissions.

At 1080p, 10-bit 4:2:2, the revised minimal macOS build reported 62.75,
111.14 and 302.45 MiB with windows of 2, 8 and 32. The default and largest
windows returned 300/300 pairs with identical generated inputs. The small
window of 2 returned only 287/300. Window size is a tradeoff. Check coverage
before interpreting a score.

On arm64 macOS the two focused FATE cases, the 12 end-of-stream graphs
and the output queue probe also passed a separate AddressSanitizer and
UndefinedBehaviorSanitizer build with leak detection disabled.
