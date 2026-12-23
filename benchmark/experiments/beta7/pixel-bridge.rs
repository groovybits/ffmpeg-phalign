// SPDX-License-Identifier: LGPL-2.1-or-later
//! Test driver for the same bounded file API and options as VideoBench.
use framealign::{align_file_frames, Options, FRAME_BYTES};
use std::io::{self, Read};

fn main() {
    let mut reader = io::stdin().lock();
    let mut header = [0_u8; 8];
    reader.read_exact(&mut header).unwrap();
    let u32le = |slice: &[u8]| u32::from_le_bytes(slice.try_into().unwrap());
    let na = u32le(&header[..4]) as usize;
    let nb = u32le(&header[4..]) as usize;
    assert!((1..=300).contains(&na) && (1..=300).contains(&nb));
    let mut input = vec![0; (na + nb) * (4 + FRAME_BYTES)];
    reader.read_exact(&mut input).unwrap();
    assert_eq!(reader.read(&mut header).unwrap(), 0);
    let (times, pixels) = input.split_at(4 * (na + nb));
    let clock: Vec<_> = times.chunks_exact(4).map(|t| i64::from(u32le(t))).collect();
    for ts in [&clock[..na], &clock[na..]] {
        assert!(ts.windows(2).all(|t| t[1] > t[0]));
        assert!(ts[ts.len() - 1] <= 60_000_000);
    }
    let (a, b) = pixels.split_at(na * FRAME_BYTES);
    let pairs = align_file_frames(
        a,
        &clock[..na],
        b,
        &clock[na..],
        Options {
            relock: false,
            ..Options::enhanced()
        },
    )
    .unwrap();
    let rows: Vec<_> = pairs
        .iter()
        .map(|p| [p.reference, p.candidate, p.distance])
        .collect();
    println!("{rows:?}");
}
