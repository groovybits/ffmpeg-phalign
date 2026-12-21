// SPDX-License-Identifier: LGPL-2.1-or-later
// Test-only instrument compiled next to the detector. Does not access labels.
fn stage(raw: [&[u8]; 2], times: [&[i64]; 2], pair: [usize; 2]) -> &'static str {
    let size = (256, 144);
    let stride = size.0 * size.1 * 3 / 2;
    if !regular(times, pair, 3) {
        return "clock_or_edge";
    }
    let mut stage = 0;
    for a in [0, 1] {
        let (i, j) = (pair[a], pair[1 - a]);
        let img = |k: usize, n: usize| &raw[k][n * stride..(n + 1) * stride];
        let frames = [img(a, i - 1), img(a, i), img(a, i + 1), img(1 - a, j)];
        if let Some(center) = measure(frames, size) {
            stage = stage.max(1);
            for d in [0, 1] {
                if let Some(r) = center.radius(d) {
                    stage = stage.max(2);
                    if regular(times, pair, r) {
                        return "sequence_or_locks";
                    }
                }
            }
        }
    }
    [
        "no_usable_region",
        "center_evidence",
        "extended_clock_or_edge",
    ][stage]
}

use std::{
    fs,
    io::{self, Read},
};

fn main() {
    let mut src = String::new();
    io::stdin().read_to_string(&mut src).unwrap();
    let mut rows = src.lines();
    let pictures = ["a.yuv", "b.yuv"].map(|name| fs::read(name).unwrap());
    let clocks = [0, 1].map(|d| {
        let times: Vec<i64> = rows
            .next()
            .unwrap()
            .split_whitespace()
            .map(|v| v.parse().unwrap())
            .collect();
        assert!(times.len() <= 2048 && times.windows(2).all(|w| w[1] > w[0]));
        assert_eq!(pictures[d].len(), times.len() * 256 * 144 * 3 / 2);
        times
    });
    let frames = pictures.each_ref().map(|p| p.as_slice());
    let times = clocks.each_ref().map(|p| p.as_slice());
    let mut queries = Vec::new();
    for text in rows {
        let mut numbers = text.split_whitespace().map(|s| s.parse::<usize>().unwrap());
        let (i, j) = (numbers.next().unwrap(), numbers.next().unwrap());
        assert!(i < times[0].len() && j < times[1].len());
        queries.push((i, j));
    }
    let hits = evaluate(frames, times, (256, 144), &queries, true);
    for (i, j) in queries {
        let reason = if hits.binary_search(&(i, j)).is_ok() {
            "withheld"
        } else {
            stage(frames, times, [i, j])
        };
        println!("{i} {j} {reason}");
    }
}
