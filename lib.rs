// Copyright (c) 2026 Christi Kennedy
// SPDX-License-Identifier: LGPL-2.1-or-later
//! Alignment and quality graphs for a patched FFmpeg 9.0.1 executable.
//! The executable and its optional libvmaf support are supplied separately.
//! No build scripts, downloads or system changes.
//!
//! ```
//! use ffmpeg_phalign::{Filter, Metric};
//! let graph = Filter::FrameAlign.quality_graph(Metric::Vmaf);
//! assert!(graph.ends_with("[candidate][reference]libvmaf[quality]"));
//! ```
#![forbid(unsafe_code)]

/// Native FFmpeg filter implementations for phash and phalign.
pub const PHALIGN_C: &str = include_str!("vf_phalign.c");
/// FFmpeg adapter to the separately built FrameAlign static library.
pub const FRAMEALIGN_C: &str = include_str!("vf_framealign.c");
/// Register the native filters only, against FFmpeg 9.0.1.
pub const NATIVE_PATCH: &str = include_str!("register.patch");
/// Register native filters and the Rust adapter together, against FFmpeg 9.0.1.
pub const BRIDGE_PATCH: &str = include_str!("bridge.patch");

/// Sources for the optional audio and mixed media filters, built with the matching FrameAlign core.
pub const AUDIOALIGN_C: &str = include_str!("af_audioalign.c");
pub const AUDIOALIGN_H: &str = include_str!("audioalign.h");
/// Apply after BRIDGE_PATCH.
pub const AUDIO_PATCH: &str = include_str!("audio.patch");

/// Filter graph returning the common mono audio interval for sample comparison.
pub const AUDIO_GRAPH: &str = "[0:a:0][1:a:0]audioalign[ar][ac]";

/// Return independent video and mono audio analysis pairs on four outputs.
pub fn av_graph() -> String {
    let profile = Filter::FrameAlign.spec().trim_start_matches("framealign=");
    format!("[0:v:0][1:v:0][0:a:0][1:a:0]avalign={profile}[vr][vc][ar][ac]")
}

/// Match the standalone CLI's default median63 profile on equivalent
/// decoded pictures. Requires the Rust adapter with cli_defaults support.
pub const CLI_PROFILE: &str = "framealign=cli_defaults=1";

/// Pair inputs by position without recognizing a picture. Index records carry
/// no distance and are excluded from [`parse_pair`]. Requires an adapter
/// advertising `alignment` in `-h filter=framealign`.
pub const INDEX_PROFILE: &str = "framealign=alignment=off";

/// Conditional matching for two completed local files. The adapter has
/// no demuxer access, so the caller is responsible for the file declaration.
pub const FILE_PROFILE: &str =
    "framealign=file_recovery=1:texture=1:blend_guard=1:context=1:guard_replays=1:guard_chroma=1";

/// Completed files with verified frame reuse. Consecutive pairs may share
/// the slower input index. Use a build that lists the rate_map option.
pub const RATE_PROFILE: &str = "framealign=file_recovery=1:rate_map=1";

/// Tested filter profiles. Both take reference video first and candidate second.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Filter {
    /// Native PHAlign with a 32-picture window and YUV differences.
    PhAlign,
    /// Rust-backed FrameAlign with all six experimental checks.
    FrameAlign,
}

/// A downstream full-reference video metric.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Metric {
    Psnr,
    Ssim,
    /// Requires an FFmpeg build with libvmaf.
    Vmaf,
}

impl Filter {
    /// Filter specification without pad labels.
    pub const fn spec(self) -> &'static str {
        match self {
            Self::PhAlign => "phalign=window=32:sadd=1",
            Self::FrameAlign => "framealign=relock=1:texture=1:blend_guard=1:context=1:guard_replays=1:guard_chroma=1",
        }
    }

    /// Pass this string as one argument after `-filter_complex`.
    /// Use `-map [quality]` for the output. Metrics only cover returned pairs.
    pub fn quality_graph(self, metric: Metric) -> String {
        let metric = match metric {
            Metric::Psnr => "psnr",
            Metric::Ssim => "ssim",
            Metric::Vmaf => "libvmaf",
        };
        format!(
            "[0:v][1:v]{}[reference][candidate];[candidate][reference]{metric}[quality]",
            self.spec()
        )
    }
}

/// Original timestamps use each input's stream time base. FFmpeg's missing
/// timestamp sentinel is represented as `None`. All indices are zero-based.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Pair {
    pub index: u64,
    pub reference: u64,
    pub candidate: u64,
    pub distance: u8,
    pub reference_pts: Option<i64>,
    pub candidate_pts: Option<i64>,
}

/// Extract one alignment pair from an FFmpeg info log line.
/// Returns `None` for unrelated lines, missing fields and invalid distances.
/// Trailing fields such as cadence steps may differ between the filters.
///
/// ```
/// let line = "pair=0 reference=7 candidate=0 distance=2 reference_pts=280 candidate_pts=0";
/// let pair = ffmpeg_phalign::parse_pair(line).unwrap();
/// assert_eq!(pair.reference, 7);
/// ```
pub fn parse_pair(line: &str) -> Option<Pair> {
    if line.trim_end().contains(['\r', '\n']) {
        return None;
    }
    if line
        .split_ascii_whitespace()
        .any(|v| matches!(v, "alignment=off" | "source=index" | "measured=0"))
    {
        return None;
    }
    let mut parts = line
        .split_ascii_whitespace()
        .skip_while(|x| !x.starts_with("pair="));
    let mut field = |key: &str| parts.next()?.strip_prefix(key);
    let index = field("pair=")?.parse().ok()?;
    let reference = field("reference=")?.parse().ok()?;
    let candidate = field("candidate=")?.parse().ok()?;
    let distance = field("distance=")?.parse().ok()?;
    if distance > 64 {
        return None;
    }
    let pts = |v: i64| (v != i64::MIN).then_some(v);
    Some(Pair {
        index,
        reference,
        candidate,
        distance,
        reference_pts: pts(field("reference_pts=")?.parse().ok()?),
        candidate_pts: pts(field("candidate_pts=")?.parse().ok()?),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn preserves_input_timestamps_and_skips_unrelated_logs() {
        let line = "[Parsed_framealign_0 @ 0] pair=1 reference=15 candidate=13 distance=3 reference_pts=-10 candidate_pts=-9223372036854775808 steps=1,1,4";
        let pair = parse_pair(line).unwrap();
        assert_eq!(pair.reference_pts, Some(-10));
        assert_eq!(pair.candidate_pts, None);
        assert_eq!(
            (pair.index, pair.reference, pair.candidate, pair.distance),
            (1, 15, 13, 3)
        );
        assert_eq!(parse_pair("reference_count=4 matched=4"), None);
        assert_eq!(parse_pair(&line.replace("distance=3", "distance=65")), None);
        assert_eq!(parse_pair(&line.replace("candidate=13 ", "")), None);
        assert_eq!(parse_pair(&format!("{line}\n{line}")), None);
    }

    #[test]
    fn positional_records_are_never_recognition_matches() {
        assert_eq!(INDEX_PROFILE, "framealign=alignment=off");
        let line = "pair=0 reference=0 candidate=0 distance=0 reference_pts=0 candidate_pts=0";
        assert!(parse_pair(line).is_some());
        for token in ["source=index", "measured=0", "alignment=off"] {
            assert_eq!(parse_pair(&format!("{line} {token}")), None);
        }
        assert_eq!(
            parse_pair("position=0 reference=0 candidate=0 source=index alignment=off measured=0"),
            None
        );
    }

    #[test]
    fn filter_sources_and_patches_agree() {
        assert!(AUDIOALIGN_C.contains("ff_af_audioalign"));
        assert!(AUDIOALIGN_H.contains("AudioHit"));
        assert!(AUDIO_PATCH.contains("ff_avf_avalign"));
        assert!(FRAMEALIGN_C.contains("ff_avf_avalign"));
        assert!(av_graph().contains("avalign=relock=1"));
        assert!(av_graph().ends_with("[vr][vc][ar][ac]"));
        assert!(PHALIGN_C.contains("ff_vf_phalign"));
        assert!(FRAMEALIGN_C.contains("ff_vf_framealign"));
        assert!(FRAMEALIGN_C.contains("\"rate_map\""));
        assert_eq!(RATE_PROFILE, "framealign=file_recovery=1:rate_map=1");
        assert_eq!(
            FILE_PROFILE,
            Filter::FrameAlign
                .spec()
                .replace("relock=1", "file_recovery=1")
        );
        assert!(NATIVE_PATCH.contains("ff_vf_phalign"));
        assert!(!NATIVE_PATCH.contains("ff_vf_framealign"));
        assert!(BRIDGE_PATCH.contains("ff_vf_framealign"));
    }
}
