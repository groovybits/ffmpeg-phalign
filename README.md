# phash and phalign for FFmpeg

By Christi Kennedy · 0.1.0-alpha.1

`phash` adds a 64-bit perceptual hash to each picture. `phalign` takes a reference and a candidate video, looks for corresponding pictures and emits each accepted pair on the same timestamp. You can send the outputs to PSNR, SSIM, libvmaf or a side-by-side preview. Both filters run without OpenCV.

This is an experimental patch for FFmpeg 9.0.1. A matching hash alone cannot establish that two pictures are the same. A gap can mean a missing frame, an edit or insufficient evidence.

## Build

The script verifies the FFmpeg source archive, adds the filters and builds a local `ffmpeg-phalign`. It leaves the system installation alone. Use a C compiler, Make, curl, patch and tar with XZ support. For VMAF, install libvmaf and pkg-config before configuring.

```sh
sh build.sh --enable-libvmaf
./ffmpeg-phalign -hide_banner -h filter=phalign
```

Omit `--enable-libvmaf` for a build without VMAF. On Apple silicon, `sh mac-build.sh` selects the smaller tested build with libvmaf, H.264, HEVC, VP9 and FFV1 decoding. For an offline build set `FFMPEG_ARCHIVE` to the path of the FFmpeg 9.0.1 tar.xz file. Use `sh build.sh --prepare-only` to prepare the source tree.

## Reproduce a dropped picture and a black insert

The test requires Python 3.10 or later and a separate ffmpeg on PATH with testsrc2 and libx264. Give the test a new directory.

```sh
python3 demo.py ./ffmpeg-phalign demo --vmaf
```

On the 120-frame test both files had the same length. The filter returned 119 pairs. The reference had no partner for frame 27. Candidate frame 77 was black and had no partner. The report uses zero-based indices.

| Reference | Candidate | Candidate minus reference |
| --- | --- | ---: |
| 0 through 26 | 0 through 26 | 0 |
| 28 through 77 | 27 through 76 | -1 |
| 78 through 119 | 78 through 119 | 0 |

Open `demo/results/map.json` for sections, gaps, original frame numbers, hash distances and scores. `side-by-side.mkv` places the accepted reference on the left and the candidate on the right. Omit `--vmaf` when libvmaf is unavailable.

## Read the hash

```sh
./ffmpeg-phalign -v error -i demo/reference.mkv \
  -vf 'phash,metadata=print:key=lavfi.phash.hash:file=-' -an -f null -
```

Each value is 16 hexadecimal digits. The filter reduces luma to 32 by 32, computes the lowest 8 by 8 DCT coefficients, clears DC and compares each coefficient with the mean. The number of differing bits ranges from 0 to 64. This distance is separate from the quality scores.

## Feed a metric directly

```sh
./ffmpeg-phalign -i demo/reference.mkv -i demo/edited.mp4 \
  -filter_complex '[0:v][1:v]phalign=window=8:distance=10[r][c];[c][r]psnr=stats_file=psnr.txt' \
  -an -f null -
```

Replace the last filter with `ssim=stats_file=ssim.txt` or `libvmaf=log_fmt=json:log_path=vmaf.json`. The metric takes the candidate first. Normalize resolution, pixel format and color interpretation before scoring. The helper expects two same-size SDR inputs.

```sh
python3 compare.py ./ffmpeg-phalign source.mov encoded.mp4 review --preview --vmaf
```

The native filter retains the current picture, `window` future positions and two confirmation pictures per input. The window defaults to 8 and ranges from 1 to 32. Larger values use more decoded frame memory. It ranks pooled luma thumbnails, checks both directions and applies the hash limit. A new inexact alignment needs three consecutive matching pictures. The two queues advance together if no pair qualifies. A long offset can remain unresolved.

The default log lists each accepted pair and each skipped picture examined. Set `log=0` to silence the per-picture log when using the filter directly. Both outputs carry `lavfi.phalign.` metadata with suffixes `pair`, `reference`, `candidate`, `distance`, `reference_pts` and `candidate_pts`. Original PTS values use each input link's own time base. Output PTS counts pairs at the reference rate, falling back to 25 fps. Playback timing and audio synchronization are outside this analysis timeline. Processing ends at the shorter input after accounting for buffered frames. An unread tail is outside the map.

## Use a Rust frame map

For seekable files the helper can run [FrameAlign](https://github.com/groovybits/framealign) with `--temporal` and apply its pairs through standard FFmpeg filters. The second pass uses a shared 24 fps analysis clock and accepts up to 512 contiguous runs per side.

```sh
python3 compare.py "$(command -v ffmpeg)" source.mov encoded.mp4 review-rust \
  --framealign "$(command -v framealign)" --preview --vmaf
```

With FrameAlign 0.3.0-alpha.3, add `--sadd` to the two-pass command to include mean absolute changes and signed shifts in Y, Cb and Cr beside each metric result. The Rust decoder uses the full FFmpeg on PATH. The native filter works independently.

The two approaches have different matchers. FrameAlign uses a 63-bit median hash. Distances from the two modes are not interchangeable. In the generated test both returned the same source indices and identical per-pair PSNR, SSIM and VMAF results.

## Limits

The native matcher recovered 273 of 2,172 expected pairs across twelve edited, downscaled H.264 comparisons on six short local excerpts. Seven even-versus-odd controls yielded no pairs. The test set guided tuning. Static holds, heavy compression, repeated material and long trims can produce very low coverage. A short window can also accept a wrong picture. Check the map before interpreting a score. Skipping difficult pictures can bias averages upward, and joining unrelated intervals can affect temporal features in VMAF.

## Development

I used AI to implement the filters, write the comparison scripts and run tests.

## License

Copyright (c) 2026 Christi Kennedy. [LGPL-2.1-or-later](LICENSE). See [NOTICE](NOTICE).
