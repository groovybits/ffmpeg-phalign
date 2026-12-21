# ffmpeg-phalign

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

Build FFmpeg filter graphs from Rust and read the frame pairs returned by native PHAlign or the Rust-backed FrameAlign filter. This preliminary release includes the C filter sources and two alternative registration patches for FFmpeg 9.0.1. You supply a [patched FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/677ea58acb6068491419aa83124c48af045d7cce/BRIDGE.md#reproduce-the-build). Cargo does not install filters into FFmpeg.

```toml
[dependencies]
ffmpeg-phalign = "=0.1.0-alpha.2"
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

The enhanced profile requires the bridge.10 matcher. It buffers both inputs to EOF, up to 2,048 pictures per side and a separate pixel budget. For the native filter use `Filter::PhAlign`. Coverage matters because quality scores omit skipped pictures. A blend might match an instant without preserving the original picture.

[Source and build notes](https://github.com/groovybits/ffmpeg-phalign) · [Quality comparison](https://github.com/groovybits/ffmpeg-phalign/blob/677ea58acb6068491419aa83124c48af045d7cce/BLEND-METRICS.md)

Copyright (c) 2026 Christi Kennedy. LGPL-2.1-or-later. See LICENSE and NOTICE for third-party terms.
