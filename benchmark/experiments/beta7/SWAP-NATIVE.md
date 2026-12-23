# Reversed field order in the native matcher

Christi Kennedy · Ensomnia Labs · Beta 7 research · December 22, 2026

**The research build recovered all 229 proposed evaluation pairs. The safety check is still open.** It withheld all four previously missed edits on raw video while keeping the other five clean matches in each trial. With H.264 it skipped the same locations even on the clean examples. We cannot credit that as detecting the edits. This feature stays off by default.

[Research core](https://github.com/groovybits/framealign/tree/f8839db4eaee3c8bd6a67628fbc1d167896ca645) · [Preview core](https://github.com/groovybits/framealign/tree/6117138ec8f0f28098c8e4709f9ea8c7b0402038) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/e2ae64e5d813fe0414226bdd9781489e6b5f55ad) · [Earlier diagnostic](FIELD-ORDER.md)

## Fixed replay

The Rust CLI and FFmpeg's Rust-backed `framealign` filter returned the same map in both input orders. Each comparison counts once. Each row had **zero wrong timestamps, extra pairs or lost correct pairs**.

| Split | Comparisons | Prior correct | Added / proposed | Correct / eligible | Missed | Empty cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Evaluation | 210 | 10,675 | 229 / 229 | 10,904 / 18,354 (59.41%) | 7,450 | 35 → 33 |
| Development | 176 | 9,737 | 56 / 249 | 9,793 / 15,365 (63.74%) | 5,572 | 23 → 17 |

Evaluation rose from 58.16% by 1.25 percentage points on the same pictures. Seven evaluation maps changed, adding 94 pairs on Foreman, 74 on the active portrait clip, 58 on Crew and three on News. Seven development maps changed. The remaining 193 development proposals were on Bus (111) and the active landscape clip (82). Both outputs still move forward. [The 780 evaluation positions blocked by output order](FIELD-ORDER.md#the-limit-of-two-forward-outputs) remain in the denominator.

The optional `field-swap` feature looks for three consecutive neighboring exchanges with reciprocal support in the full picture and two separated regions. It retries with one input reordered at a time, keeps the original clocks, restores the original indices and requires both retries to agree. Existing locks and explicit vetoes stand. The check excludes repeated pictures and looks for concentrated error separately on luma and each chroma plane after removing a global level shift. Squaring the residuals prevents opposite stripes from canceling.

This picture-only experiment requires completed clips with equal counts of 6–300 pictures per side. The intervals between pictures must be 16–20 ms with a spread of at most 1 ms. The elapsed clocks must agree within 1 ms. Each side can contain at most 12,582,912 analysis pixels across the clip. The fixed replay is separate from live, browser and audio checks.

The [replay driver](../beta3/release_replay.py) and [transport checks](../../compare.py) compare clocks, indices, distances, steps, hints and both output streams against the decoded frames. The [audit](swap-native.py) pins the [prior maps](../beta6/audit-both.json) and [allowed proposals](field-review.json), preserves the Hamming distance of every retained pair and recomputes cadence after insertions. The [compact proof](swap-native.json) records changed maps only. Each added triple gives the zero-based reference index, delivery index and distance. Unchanged traces must match their prior digests.

## Independent safety checks

The [generated controls](swap-controls.py) cover 32 trials at 256×144 and 50 fps, with 30 distinct pairs of decoded inputs. These examples stay outside the 386 comparisons. We compare each result with the preview on the identical input and separately ask whether a changed position was matched on its clean counterpart. The preview returned no pairs on these controls.

| Group | Trials | Clean result | What happened after the change |
| --- | ---: | --- | --- |
| Raw | 6 | Six matches including (8, 9) | Each edit removed only (8, 9). All five other matches remained. |
| Negative controls | 4 | No eligible pairs | No matches on changed chroma, a shared strip, exact repeats or near repeats. |
| H.264 CRF 18 | 11 | Only (31, 30) | The same pair appeared in all ten trials. Neither target at positions 18 and 19 was matched on clean input. |
| H.264 CRF 28 | 11 | Empty | All ten trials were empty. Two decoded deliveries were identical to their clean counterparts. |

The raw tests include an 8×8 luma patch, alternating stripes and changes to Cb and Cr. These four earlier failures all address the same position. The larger 16×12 luma patch also passed. For H.264, we encoded a separate moving pattern and tested the five edits on each member of a reversal. No edited endpoint was accepted, even with another partner. The [recorded maps](swap-controls.json) distinguish a rejected edit from a skipped clean center and an identical decoded delivery.

**The control gate failed.** CRF 18 needs clean coverage at the tested location. CRF 28 needs a clean match at all, then coverage at the location under test. The next check must keep the clean match, withhold its observable edited counterpart and preserve other good pairs. Identical decoded inputs cannot establish edit detection.

## Reproduce

From this directory use Python with NumPy. The recorded run used Python 3.14.7, NumPy 2.5.2 and FFmpeg and FFprobe 9.0.1. The two offline checks read saved evidence only. The second exits 1 with `avc18 clean center absent` and `avc28 clean coverage empty`. A traceback or a different failure is a different outcome.

```sh
python3 -IB swap-native.py
python3 -IB swap-controls.py
```

### Build the two research pairs

Use Bash on macOS with Rust, the FFmpeg build tools, pkg-config, dav1d, libvmaf and zlib. Set `CORE` to a local FrameAlign repository containing both core revisions and `ARCHIVE` to the official FFmpeg 9.0.1 source tar.xz, both absolute paths. Start in this directory. Separate clean trees keep the executables and static archives paired. The short version strings alone do not identify the Rust implementation.

```bash
set -euo pipefail
out=$(mktemp -d)
filter=$(git rev-parse --show-toplevel)
test "$(shasum -a 256 "$ARCHIVE" | cut -d' ' -f1)" = cf38e0e28c7e5605942c4a77755349b0145804a397af37eb1fb4c77cb237f635
mkdir "$out/adapter"
git -C "$filter" archive e2ae64e5d813fe0414226bdd9781489e6b5f55ad | tar -xf - -C "$out/adapter"

build_pair() (
  dest="$out/$1"
  rev="$2"
  version="$3"
  shift 3
  mkdir -p "$dest/core"
  git -C "$CORE" archive "$rev" | tar -xf - -C "$dest/core"
  cd "$dest"
  export CARGO_TARGET_DIR="$dest/target" CARGO_INCREMENTAL=0
  cargo build --locked --release --manifest-path core/Cargo.toml --lib --bin framealign "$@"
  tar -xf "$ARCHIVE"
  cd ffmpeg-9.0.1
  for name in bridge audio; do patch -p1 -i "$out/adapter/$name.patch"; done
  for name in vf_phalign.c vf_framealign.c af_audioalign.c audioalign.h; do
    cp "$out/adapter/$name" libavfilter/
  done
  cp "$CARGO_TARGET_DIR/release/libframealign.a" .
  ./configure --extra-cflags='-DFRAMEALIGN_TRACE -DFRAMEALIGN_REGIONAL' \
    --extra-version="framealign-0.3.0-beta.7$version" \
    --disable-autodetect --disable-debug --disable-doc --disable-ffplay --disable-ffprobe \
    --enable-libvmaf --enable-libdav1d --enable-zlib --enable-securetransport --disable-avdevice \
    --disable-encoders --enable-encoder=wrapped_avframe,rawvideo,ffv1,png,pcm_s16le,pcm_f32le,aac \
    --disable-decoders --enable-decoder=h264,hevc,ffv1,rawvideo,wrapped_avframe,png,mjpeg,vp9,mpeg2video,libdav1d,pcm_s16le,pcm_s24le,pcm_f32le,aac,mp3,flac,ac3 \
    --disable-filters --enable-filter=framealign,phash,phalign,settb,psnr,ssim,libvmaf,split,scale,format,showinfo,metadata,setpts,trim,select,null,nullsink,testsrc2,color,concat,xstack,hstack,fps,loop,drawbox,aresample,anull,extractplanes,vstack,audioalign,avalign,aformat,asplit,atrim,asetpts,anullsrc,ashowinfo,anullsink,volume,sine,adelay,apad
  make -j3 ffmpeg EXTRALIBS-ffmpeg=libframealign.a
  test ffmpeg -nt libframealign.a
  cp ffmpeg "$CARGO_TARGET_DIR/release/framealign" "$dest/"
  shasum -a 256 "$dest/framealign" "$dest/ffmpeg"
)
build_pair preview 6117138ec8f0f28098c8e4709f9ea8c7b0402038 ''
build_pair candidate f8839db4eaee3c8bd6a67628fbc1d167896ca645 -field-research --features field-swap
```

An archive supplied through `EXTRALIBS-ffmpeg` can change while Make still considers the executable current. For a Rust-only rebuild in an **already built** FFmpeg tree, copy the new archive again and force the link with `make -j3 -W fftools/ffmpeg.o ffmpeg EXTRALIBS-ffmpeg=libframealign.a`. This command assumes the object exists. Repeat the timestamp check, copy both new executables and verify the pair again.

### Rerun the measurements

Keep the full fixture FFmpeg with libx264 and FFprobe on PATH. The two patched builds above are passed explicitly. Use a verified [source cache](../../RUNS.md#local-execution) in `CACHE` containing the 13 original, non-reserve sources. The controls need no external footage. Leave at least 16 GiB plus 64 MiB free for their staging check. Use a new output directory for each run. Binary hashes can differ after a rebuild. The deterministic maps must agree.

```bash
python3 -IB ../beta3/release_replay.py --build "$out/candidate" --cache "$CACHE" --out "$out/replay" --split evaluation
python3 -IB ../beta3/release_replay.py --build "$out/candidate" --cache "$CACHE" --out "$out/replay" --split development
python3 -IB swap-native.py --run "$out/replay"
python3 -IB swap-controls.py --preview "$out/preview" --candidate "$out/candidate" \
  --checkpoints "$out/checkpoints" --verify swap-controls.json
```

The last command also exits 1 when the two recorded coverage failures reproduce. To save new evidence in a working copy, add `--save` to the native audit or omit `--verify swap-controls.json` and redirect the controls' standard output to a new file. Keep the exit status visible.
