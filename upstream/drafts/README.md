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

On macOS arm64 the C build passed both targeted tests and 432 enabled
FATE tests in total. This was a minimal configuration without an external
sample corpus. Ten diagnostic cases recovered all 299 expected pairs.
Both 1080p 10-bit 4:2:2 directions omitted indices 45 through 48 and
returned 295 pairs. All emitted pairs had the expected correspondence
and equal pixels. The diagnostic deliberately exits nonzero for this gap.
A score over those pairs alone cannot describe omitted frames.

Review still includes asymmetric output consumption, end-of-stream
handling and the scope of the heuristic on ambiguous material. Neither
the diagnostic nor the comparison filter establishes the cause of loss.

For the end-of-stream check, run `python3 "$here/phalign/flow.py" "$PWD/ffmpeg"`.
Twelve graphs alternate the shorter input and the trimmed output. They
include an empty input, an unbounded source and unequal finite durations.
All twelve exited with the expected picture counts on macOS arm64.
The other output drains to a sink. This does not test an indefinitely
stalled consumer.
