# ffmpeg-phalign

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

**1.2.0 · Compare ten seconds of 1080p30 with the default buffer**

The combined build now gives `framealign` and the video side of `avalign` a shared **2,048 MiB** picture budget across both inputs. Two ten-second 1920×1080 clips at 30 fps fit at 8-bit 4:2:0. Memory grows as frames arrive. Leave room for decoder and filter overhead.

Use `framealign=buffer_mib=384` to restore the previous budget or `framealign=buffer_mib=4096` for more room. The range is 1–65,536 MiB. The separate limits of 2,048 frames per input and 134,217,728 pixels per input for optional regional recovery still apply.

Build with FrameAlign 1.2.0 and FFmpeg 9.0.1. For continuous input, use the separate rolling `phalign` filter. It now holds one additional picture per input to verify four-picture gaps. The search window remains 1–32 pictures.

Build FFmpeg filter graphs from Rust and read the frame pairs returned by native PHAlign or the Rust-backed FrameAlign filter. This crate includes the C filter sources and registration patches for FFmpeg 9.0.1. You supply a [patched FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v1.2.0/README.md#rust-and-c-filters-together). Cargo does not install filters into FFmpeg.

**Compare by position** · Recognition stays on by default. Use `INDEX_PROFILE` only for an independently verified one-to-one encode when `ffmpeg-phalign -hide_banner -h filter=framealign` lists `alignment`. The filter pairs by decoded index and reports any excess frames at the end. It skips recognition, so `parse_pair` excludes these records. A downstream quality score alone cannot establish frame identity.

**Standalone tracking** · Build the filter against [FrameAlign 1.2.0](https://github.com/groovybits/framealign/tree/suite-v1.2.0). The bridge script links the matching Rust core into FFmpeg. The Cargo graph helpers have no dependencies. Choose `CLI_PROFILE` to use the standalone matcher settings on identical limited-range 8-bit 4:2:0 working pictures. Check for `cli_defaults` with `ffmpeg-phalign -hide_banner -h filter=framealign`. The ordinary filter and C PHAlign keep their separate profiles.

**0.4.0 · Previous native benchmark** · Across [386 fixed comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/1cf06802838c06a83dd5d06029620431906cd1d7/benchmark/experiments/studio04/RESULTS.md), the CLI and the Rust-backed FFmpeg filter recovered 22,840 of 33,719 eligible pairs (67.74%), up from 20,412 (60.54%). They kept every previously correct pair with no wrong or duplicate pairs observed in either input order. On the 210 evaluation cases alone, coverage rose from 58.16% to 63.77%. These results cover optional regional recovery on short files. Browser previews, live inputs and the C `phalign` filter have separate behavior.

**Different frame rates** · Build the current filter and FrameAlign sources together. For two completed files, `RATE_PROFILE` selects `framealign=file_recovery=1:rate_map=1`. Check the filter help for `rate_map` first. The optional pass can reuse a slower picture for consecutive verified matches. Output pads retain the original picture indices and timestamps in frame metadata. Use `gap_spans=1` to see unmatched ranges. Repeated pictures contribute once per emitted pair to downstream quality filters. Leave this option off for one-to-one comparisons and live input.

The Rust-backed `framealign` filter distinguishes planned pairs from dispatch. Check downstream output for the frames actually written. The `FILE_PROFILE` graph selects `file_recovery=1` for completed files. Leave file recovery and relock off for local tracking.

```toml
[dependencies]
ffmpeg-phalign = { git = "https://github.com/groovybits/ffmpeg-phalign.git", tag = "suite-v1.2.0" }
```

```rust
use ffmpeg_phalign::{Filter, Metric, parse_pair};
use std::process::Command;

let result = Command::new("ffmpeg-phalign")
    .args(["-nostdin", "-nostats", "-i", "reference.mkv", "-i", "candidate.mkv"])
    .arg("-filter_complex").arg(Filter::FrameAlign.quality_graph(Metric::Ssim))
    .args(["-map", "[quality]", "-f", "null", "-"])
    .output()?;
let log = String::from_utf8_lossy(&result.stderr);
if !result.status.success() {
    return Err(log.into_owned().into());
}
for pair in log.lines().filter_map(parse_pair) {
    println!("{} -> {}", pair.reference, pair.candidate);
}
Ok::<(), Box<dyn std::error::Error>>(())
```

The video adapter buffers both inputs to EOF, up to 2,048 pictures per side and a separate pixel budget. For the native filter use `Filter::PhAlign`. Coverage matters because quality scores omit skipped pictures. A blend might match an instant without preserving the original picture.

## Optional acoustic measurements

`ffmpeg_phalign::AUDIO_GRAPH` produces two aligned mono outputs. `ffmpeg_phalign::av_graph()` gives two independent video and audio pairs on four outputs. The A/V timing log measures how sync changed relative to a reference. The audio filters accept up to 12 seconds per side, converted to 48 kHz mono, and require a reliable constant lag within two seconds. Use `-loglevel verbose` to see acoustic timing anchors.

Apply `AUDIO_PATCH` after `BRIDGE_PATCH` when adding these filters. The equivalent [build script](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v1.2.0/build-bridge.sh) supplies the source files and builds the Rust static library. The video-only path works without audio.

[Audio tests](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v1.2.0/test_audioalign.py) · [Source and build notes](https://github.com/groovybits/ffmpeg-phalign) · [Quality comparison](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v0.2.0-beta.10/BLEND-METRICS.md)

Copyright (c) 2026 Christi Kennedy. LGPL-2.1-or-later. See LICENSE and NOTICE for third-party terms.
