# ffmpeg-phalign

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

Build FFmpeg filter graphs from Rust and read the frame pairs returned by native PHAlign or the Rust-backed FrameAlign filter. This crate includes the C filter sources and registration patches for FFmpeg 9.0.1. You supply a [patched FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v0.2.0-beta.10/BRIDGE.md#reproduce-the-build). Cargo does not install filters into FFmpeg.

**0.4.0 · Native frame matching** · Build the FFmpeg `framealign` filter against [FrameAlign 0.4.0](https://github.com/groovybits/framealign). The Rust-backed filter can use motion around a candidate when matching compressed pictures, irregular timestamps or reversed field timing. The separate C `phalign` filter is unchanged.

Across [386 fixed comparisons](https://github.com/groovybits/ffmpeg-phalign/blob/1cf06802838c06a83dd5d06029620431906cd1d7/benchmark/experiments/studio04/RESULTS.md), the CLI and the Rust-backed FFmpeg filter recovered 22,840 of 33,719 eligible pairs (67.74%), up from 20,412 (60.54%). They kept every previously correct pair with no wrong or duplicate pairs observed in either input order. On the 210 evaluation cases alone, coverage rose from 58.16% to 63.77%. These results cover optional regional recovery on short files. Browser previews, live inputs and the C `phalign` filter have separate behavior.

The Rust-backed `framealign` filter distinguishes planned pairs from dispatch. Check downstream output for the frames actually written. The `FILE_PROFILE` graph selects `file_recovery=1` for completed files. Leave file recovery and relock off for local tracking.

```toml
[dependencies]
ffmpeg-phalign = "=0.4.0"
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

Apply `AUDIO_PATCH` after `BRIDGE_PATCH` when adding these filters. The equivalent [build script](https://github.com/groovybits/ffmpeg-phalign/blob/main/build-bridge.sh) supplies the source files and builds the Rust static library. The video-only path works without audio.

[Audio graphs and tests](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v0.2.0-beta.10/AUDIO.md) · [Source and build notes](https://github.com/groovybits/ffmpeg-phalign) · [Quality comparison](https://github.com/groovybits/ffmpeg-phalign/blob/suite-v0.2.0-beta.10/BLEND-METRICS.md)

Copyright (c) 2026 Christi Kennedy. LGPL-2.1-or-later. See LICENSE and NOTICE for third-party terms.
