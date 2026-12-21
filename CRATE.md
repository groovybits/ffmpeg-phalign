# ffmpeg-phalign

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

Build FFmpeg filter graphs from Rust and read the frame pairs returned by native PHAlign or the Rust-backed FrameAlign filter. This preliminary release includes the C filter sources and registration patches for FFmpeg 9.0.1. You supply a [patched FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/BRIDGE.md#reproduce-the-build). Cargo does not install filters into FFmpeg.

The registry example below uses the earlier alpha.5 API. This source checkout adds `FILE_PROFILE` for completed files with bridge.13. Its graph uses `file_recovery=1` in place of `relock=1`. Leave both off for local tracking. See [build and verification](https://github.com/groovybits/ffmpeg-phalign/blob/research/rust-bridge/BRIDGE.md#conditional-file-recovery).

```toml
[dependencies]
ffmpeg-phalign = "=0.1.0-alpha.5"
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

Build these adapters with FrameAlign 0.3.0-alpha.9-bridge.13 sources. The older alpha.5 adapters use bridge.12. The video adapter buffers both inputs to EOF, up to 2,048 pictures per side and a separate pixel budget. For the native filter use `Filter::PhAlign`. Coverage matters because quality scores omit skipped pictures. A blend might match an instant without preserving the original picture.

## Optional acoustic measurements

`ffmpeg_phalign::AUDIO_GRAPH` produces two aligned mono outputs. `ffmpeg_phalign::av_graph()` gives two independent video and audio pairs on four outputs. The A/V timing log measures how sync changed relative to a reference. The audio filters accept up to 12 seconds per side, converted to 48 kHz mono, and require a reliable constant lag within two seconds. Use `-loglevel verbose` to see acoustic timing anchors.

Apply `AUDIO_PATCH` after `BRIDGE_PATCH` when adding these filters. The equivalent [build script](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/build-bridge.sh) supplies the source files and builds the Rust static library. The video-only path works without audio.

[Audio graphs and tests](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/AUDIO.md) · [Source and build notes](https://github.com/groovybits/ffmpeg-phalign) · [Quality comparison](https://github.com/groovybits/ffmpeg-phalign/blob/0c3cae55c67f82d3e70e29184126ca17e893f970/BLEND-METRICS.md)

Copyright (c) 2026 Christi Kennedy. LGPL-2.1-or-later. See LICENSE and NOTICE for third-party terms.
