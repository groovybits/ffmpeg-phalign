// SPDX-License-Identifier: LGPL-2.1-or-later
use ffmpeg_phalign::{parse_pair, Filter, Metric};
use framealign::{align_frames, Options};
use std::{env, fs, process::Command};

fn times(path: &str) -> Vec<i64> {
    fs::read_to_string(path)
        .unwrap()
        .lines()
        .map(|s| s.parse().unwrap())
        .collect()
}

fn main() {
    let args: Vec<_> = env::args().collect();
    let frames = [fs::read("a.raw").unwrap(), fs::read("b.raw").unwrap()];
    let pts = [times("a.pts"), times("b.pts")];
    let ticks = [times("a.ticks"), times("b.ticks")];
    let cli = fs::read_to_string("pairs.txt").unwrap();
    let expected: Vec<_> = cli
        .lines()
        .map(|line| {
            let fields: Vec<usize> = line
                .split_ascii_whitespace()
                .map(|s| s.parse().unwrap())
                .collect();
            [fields[0], fields[1], fields[2]]
        })
        .collect();
    assert_eq!(expected.len(), 119);
    for (a, b) in [(0, 1), (1, 0)] {
        let pairs = align_frames(
            &frames[a],
            &pts[a],
            &frames[b],
            &pts[b],
            Options::enhanced(),
        )
        .unwrap();
        assert_eq!(pairs.len(), expected.len());
        for (p, e) in pairs.iter().zip(&expected) {
            assert_eq!(
                (
                    p.reference as usize,
                    p.candidate as usize,
                    p.distance as usize
                ),
                (e[a], e[b], e[2])
            );
        }
        for filter in [Filter::FrameAlign, Filter::PhAlign] {
            for metric in [Metric::Ssim, Metric::Psnr, Metric::Vmaf] {
                let graph = filter.quality_graph(metric);
                let run = Command::new(&args[1])
                    .args([
                        "-nostdin",
                        "-hide_banner",
                        "-nostats",
                        "-i",
                        &args[a + 2],
                        "-i",
                        &args[b + 2],
                        "-filter_complex",
                        &graph,
                        "-map",
                        "[quality]",
                        "-f",
                        "null",
                        "-",
                    ])
                    .output()
                    .unwrap();
                let log = String::from_utf8_lossy(&run.stderr);
                assert!(run.status.success(), "{log}");
                let rows = log.lines().filter_map(parse_pair).collect::<Vec<_>>();
                assert_eq!(rows.len(), log.matches(" reference_pts=").count());
                assert_eq!(rows.len(), expected.len());
                for (i, (x, e)) in rows.iter().zip(&expected).enumerate() {
                    assert_eq!(
                        (x.index, x.reference, x.candidate),
                        (i as u64, e[a] as u64, e[b] as u64)
                    );
                    assert_eq!(x.reference_pts, Some(ticks[a][e[a]]));
                    assert_eq!(x.candidate_pts, Some(ticks[b][e[b]]));
                    if filter == Filter::FrameAlign {
                        assert_eq!(x.distance as usize, e[2]);
                    }
                }
                println!("{a}->{b} {filter:?} {metric:?} {} pairs", rows.len());
            }
        }
    }
}
