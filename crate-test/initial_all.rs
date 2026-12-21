// SPDX-License-Identifier: LGPL-2.1-or-later
//! Test-only driver for the same internal veto as the CLI and FFmpeg.
//! The Python harness supplies its own generated 256x144 decoded fixtures.
mod initial;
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
    let hits = initial::evaluate(frames, times, (256, 144), &queries, false);
    let reverse: Vec<_> = queries.iter().map(|&(i, j)| (j, i)).collect();
    let other = initial::evaluate(
        [frames[1], frames[0]],
        [times[1], times[0]],
        (256, 144),
        &reverse,
        false,
    );
    assert!(hits.iter().map(|&(i, j)| (j, i)).eq(other));
    for (i, j) in hits {
        println!("{i} {j}");
    }
}
