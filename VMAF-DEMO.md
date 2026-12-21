# Align two videos before VMAF

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/) · FFmpeg PHAlign source preview 0.1.0-alpha.3

[Watch the 29-second comparison](https://github.com/groovybits/ffmpeg-phalign/releases/download/v0.1.0-alpha.3/PHAlign-VMAF-Demo.mp4) · [Download the inputs and test](https://github.com/groovybits/ffmpeg-phalign/releases/download/v0.1.0-alpha.3/PHAlign-VMAF-Kit.zip) · [Release notes](https://github.com/groovybits/ffmpeg-phalign/releases/tag/v0.1.0-alpha.3)

Pause at delivery frame 68. By timestamp, it faces reference 68, just before a cut. Its actual source is reference 72, the first picture after the cut. Their respective VMAF scores are 0.00 and 99.54. The H.264 picture is identical in both comparisons.

## Reproduce the experiment

The [script](vmaf_demo.py) generates its own test pattern. It needs Python 3.10+, a full `ffmpeg` with testsrc2, hflip, FFV1 and libx264, and `ffprobe` on PATH. Choose a new output directory for each run. To verify the controls alone, an ordinary FFmpeg with libvmaf is sufficient.

```sh
python3 vmaf_demo.py controls --control-only
```

For automatic matching, use a separate [FFmpeg 9.0.1 bridge build](https://github.com/groovybits/ffmpeg-phalign/blob/v0.1.0-alpha.3/BRIDGE.md#reproduce-the-build) with libvmaf. If building from source, use the tagged checkout and an empty sibling directory. Install the FFmpeg build prerequisites, pkg-config, libvmaf and Rust first.

```sh
git clone --branch v0.1.0-alpha.3 https://github.com/groovybits/ffmpeg-phalign.git phalign-demo
cd phalign-demo
git clone --branch research/ffmpeg-bridge https://github.com/groovybits/framealign.git ../demo-core
git -C ../demo-core switch --detach f10a966443c61954730ba9eaac0fd1299277be08
sh build-bridge.sh ../demo-core --enable-libvmaf --enable-filter=libvmaf
```

Set `FF` to the absolute executable path printed by the build. The optional standalone comparison uses the CLI from [framealign on crates.io](https://crates.io/crates/framealign/0.3.0-alpha.9-bridge.10). Omit the first command and the `--cli` argument if only testing the two filters.

```sh
cargo install framealign --version '=0.3.0-alpha.9-bridge.10' --locked --root ./demo-tools
python3 vmaf_demo.py demo-run --ffmpeg "$FF" --cli ./demo-tools/bin/framealign
```

## Send matched pairs directly to libvmaf

From the generated `demo-run` directory or the kit’s `example` directory, use reference first and delivery second at the alignment filter. Pass **delivery first and reference second** to libvmaf. Each command decodes the two inputs once. No intermediate aligned encode is needed.

```sh
"$FF" -nostdin -i reference.mkv -i delivery.mkv -filter_complex \
  '[0:v][1:v]phalign=window=32:sadd=1[r][d];[d][r]libvmaf=log_fmt=json:log_path=native-check.json[v]' \
  -map '[v]' -f null -

"$FF" -nostdin -i reference.mkv -i delivery.mkv -filter_complex \
  '[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1:guard_replays=1:guard_chroma=1[r][d];[d][r]libvmaf=log_fmt=json:log_path=rust-check.json[v]' \
  -map '[v]' -f null -
```

For a Rust client, [ffmpeg-phalign](https://crates.io/crates/ffmpeg-phalign/0.1.0-alpha.2) builds these graphs and reads the pair logs. Cargo does not modify FFmpeg. The FFmpeg source release and the Rust helper have independent versions.

```toml
[dependencies]
framealign = "=0.3.0-alpha.9-bridge.10"
ffmpeg-phalign = "=0.1.0-alpha.2"
```

## Check the result

Each file contains 144 pictures at 24 fps and 640 × 360. Numbering starts at zero. The lossless FFV1 reference flips horizontally at frame 72. The H.264 CRF 24 delivery has four leading black frames, omits source frames 40–47 and inserts four more black frames at delivery 100–103. Equal lengths hide all three edits.

| Pairing rule | Pictures scored | Mean VMAF |
| --- | ---: | ---: |
| Same timestamps, all pictures | 144 | 42.3261 |
| Same timestamps, exclude both black inserts from both timelines | 136 | 44.8015 |
| Independent selection from the known edit | 136 | 98.1223 |
| Native PHAlign | 136 | 98.1223 |
| Rust-backed FrameAlign | 136 | 98.1223 |

On the same 136 delivery pictures the difference is **53.32 VMAF points**. Removing inserts alone explains very little of the difference. The score measures the surviving pictures. Neither the higher score nor the alignment restores the eight missing frames or accounts for the viewer’s experience of the interruption.

Both filters recovered 136 of 136 eligible pairs in either input order, with 0 wrong among 136 accepted in each run. Coverage is 136/144, or 94.44% of each file. The CLI and Rust filter agreed on indices and distances. The script checks the original input timestamps, keeps the VMAF input roles fixed in reverse runs and checks each score against a separate FFmpeg select/setpts graph built from the known edit. The edit map never enters either matcher. See [frames.csv](vmaf-frames.csv) and [summary.json](vmaf-summary.json). Results use FFmpeg 9.0.1, libvmaf 3.2.0 and model vmaf_v0.6.1. Encoders and metric versions may change the numbers.

These are results for one generated edit. Native PHAlign can miss interruptions beyond its look-ahead. The experimental Rust filter waits for both inputs to finish, up to 2,048 pictures per input and 268,435,456 pixels combined. Use equal-size fixed-format limited-range 8-bit YUV420P. Motion, blended frames and repeated pictures can make a match ambiguous. See the [blend controls](https://github.com/groovybits/ffmpeg-phalign/blob/v0.1.0-alpha.3/BLEND-METRICS.md). The common output clock counts accepted pairs. Keep the original timestamps for diagnosing edits.
