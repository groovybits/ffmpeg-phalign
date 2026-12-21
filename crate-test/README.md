# Check the two Rust packages on a known video edit

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

The five-second [generator](https://github.com/groovybits/framealign/blob/7d5d48b832463943b547c349255408aec2ddcd09/motion.py) drops picture 27 and inserts black at output position 77. Both files still have 120 pictures. The expected map has 119 distinct pairs. All positions start at zero.

On this edit, the packaged FrameAlign CLI and library recovered all 119 pairs in both input orders. The Rust-backed FFmpeg filter and native PHAlign each emitted the expected 119 pairs with both original timestamps on every run. All 12 graphs ran successfully across two filters, three metrics and two input orders. The Rust paths also agreed on every hash distance. Native PHAlign uses its own hash.

This checks one edit and the connections between programs. It does not measure general accuracy or require equal quality scores between metrics.

## Run the comparison

Start in the root of the main branch of ffmpeg-phalign. Use two new directories for the source checkouts. Install Python 3.10 or newer, Rust, Cargo and a full FFmpeg with ffprobe, FFV1, libx264 and testsrc2. The [separate FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/BRIDGE.md#reproduce-the-build) also needs a C compiler, Make, pkg-config and libvmaf.

```sh
git clone -b research/ffmpeg-bridge https://github.com/groovybits/framealign.git ../test-core
git -C ../test-core switch --detach 7d5d48b832463943b547c349255408aec2ddcd09
git clone -b research/rust-bridge https://github.com/groovybits/ffmpeg-phalign.git ../test-filter
git -C ../test-filter switch --detach 0981b6b36eb3594bfc217462cfe1cc549d4d50e1
sh ../test-filter/build-bridge.sh ../test-core --enable-libvmaf --enable-filter=libvmaf
```

Set `FF` to the executable printed by the build script. Then run

```sh
python3 crate-test/check.py ../test-core ../test-filter "$FF"
```

[check.py](check.py) packages both checkouts offline, installs the CLI into a temporary directory, generates the inputs and checks the map against the known edit. It decodes gray, Cb and Cr planes and converts actual presentation timestamps to microseconds. [main.rs](main.rs) builds against the extracted packages, compares the library with the CLI and checks the indices and original clock ticks parsed from FFmpeg. Each filter feeds SSIM, PSNR and VMAF separately. Failed checks exit with an error. The test leaves the system FFmpeg unchanged.

## Audio and full-reference picture metrics

The published pair is [framealign 0.3.0-alpha.9-bridge.12](https://crates.io/crates/framealign/0.3.0-alpha.9-bridge.12) with [ffmpeg-phalign 0.1.0-alpha.5](https://crates.io/crates/ffmpeg-phalign/0.1.0-alpha.5). Follow the [audio test instructions](https://github.com/groovybits/ffmpeg-phalign/blob/0981b6b36eb3594bfc217462cfe1cc549d4d50e1/AUDIO.md#reproducing-the-generated-evidence) to test the first audio stream and relative timing.

The standalone CLI calculates the map. With a libvmaf build that supports the requested features, the FFmpeg graph below collects VMAF, PSNR by plane, floating-point SSIM and full-reference CAMBI over those aligned pictures. Put the candidate first at the metric inputs. Keep the original clocks in the alignment log.

```sh
"$FF" -hide_banner -nostats -i reference.mkv -i edited.mp4 \
  -filter_complex '[0:v:0][1:v:0]framealign=relock=1:texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1[vr][vc];[vc][vr]libvmaf=feature=name=psnr|name=float_ssim|name=cambi\\:full_ref=true:log_fmt=json:log_path=quality.json[q]' \
  -map '[q]' -f null - 2>alignment.log
```

In the five-second example, every one of the 119 paired frames had all four metric families. VMAF model selection, pixel conversion and pooling affect values. A quality score applies only to the pictures that reached the metric.

## Can common sound locate a missed picture?

[Run the acoustic search experiment](sound_hints.py) from this directory's parent using the pinned research checkout above. Use NumPy, the published CLI and the patched FFmpeg. The test generates all media in a temporary directory.

```sh
python3 -B crate-test/sound_hints.py ../test-filter "$CLI" "$FF"
```

One generated 90-picture sequence contains a slowly moving 3 × 3 patch and six identical pictures. Nine lossless variants cover no edits, a common cut, a picture-only cut, a sound-only cut, a 100 ms audio shift, silence, a loop, replacement sound and a picture hold. The generated sound is seeded noise. Results count the two input orders once. The same scene recurs across variants. Each output triple gives uniquely correct, wrong-time and ambiguous or modified positions.

| Result on nine variants | Correct | Wrong time | Ambiguous |
|---|---:|---:|---:|
| Rust map | 546 | 0 | 0 |
| Native PHAlign map | 315 | 0 | 0 |
| Video timing hints | 104 | 0 | 9 |
| Acoustic timing hints | 58 | 49 | 13 |

There were 737 eligible picture pairs. The Rust map missed 191. Acoustic hints require anchors on both sides within 90 ms and timing residuals within 6 ms. For a diagnostic only, we checked whether each proposed pair was unique and byte identical in decoded YUV and compatible with the existing order. This retained 104 video hints and 124 from the union of video and acoustic hints. All 20 additional candidates agreed with the source map. There were 67 misses left in that hypothetical union. No accepted picture was withdrawn or added to the actual filter.

A full-picture lookup alone found all 191 missed pairs. Audio helped the restricted search over timing proposals, but there is no demonstrated benefit over an exhaustive lossless lookup. A tenth case added a moving mark to every delivered picture. Neither filter withheld all changed frames. Both returned 35 time correspondences. The independent byte check admitted zero new pairs there. The next test needs compression, where byte equality will no longer suffice.
