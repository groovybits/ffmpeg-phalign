# Check the two Rust packages on a known video edit

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

The five-second [generator](https://github.com/groovybits/framealign/blob/f10a966443c61954730ba9eaac0fd1299277be08/motion.py) drops picture 27 and inserts black at output position 77. Both files still have 120 pictures. The expected map has 119 distinct pairs. All positions start at zero.

On this edit, the packaged FrameAlign CLI and library recovered all 119 pairs in both input orders. The Rust-backed FFmpeg filter and native PHAlign each emitted the expected 119 pairs with both original timestamps on every run. All 12 graphs ran successfully across two filters, three metrics and two input orders. The Rust paths also agreed on every hash distance. Native PHAlign uses its own hash.

This checks one edit and the connections between programs. It does not measure general accuracy or require equal quality scores between metrics.

## Run the comparison

Start in the root of the main branch of ffmpeg-phalign. Use two new directories for the source checkouts. Install Python 3.10 or newer, Rust, Cargo and a full FFmpeg with ffprobe, FFV1, libx264 and testsrc2. The [separate FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/ef7ade0374f5eaa40db005c3d20a4abaebd1a085/BRIDGE.md#reproduce-the-build) also needs a C compiler, Make, pkg-config and libvmaf.

```sh
git clone -b research/ffmpeg-bridge https://github.com/groovybits/framealign.git ../test-core
git -C ../test-core switch --detach f10a966443c61954730ba9eaac0fd1299277be08
git clone -b research/rust-bridge https://github.com/groovybits/ffmpeg-phalign.git ../test-filter
git -C ../test-filter switch --detach ef7ade0374f5eaa40db005c3d20a4abaebd1a085
sh ../test-filter/build-bridge.sh ../test-core --enable-libvmaf --enable-filter=libvmaf
```

Set `FF` to the executable printed by the build script. Then run

```sh
python3 crate-test/check.py ../test-core ../test-filter "$FF"
```

[check.py](check.py) packages both checkouts offline, installs the CLI into a temporary directory, generates the inputs and checks the map against the known edit. It decodes gray, Cb and Cr planes and converts actual presentation timestamps to microseconds. [main.rs](main.rs) builds against the extracted packages, compares the library with the CLI and checks the indices and original clock ticks parsed from FFmpeg. Each filter feeds SSIM, PSNR and VMAF separately. Failed checks exit with an error. The test leaves the system FFmpeg unchanged.
