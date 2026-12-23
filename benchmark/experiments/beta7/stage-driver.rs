// SPDX-License-Identifier: LGPL-2.1-or-later
// Included in an isolated, pinned copy of bridge.rs. Receives no truth or edit labels.
fn mark2(label: &str, rows: &[(usize, usize)]) {
    println!(
        "{} {:?}",
        label,
        rows.iter().map(|&(i, j)| [i, j]).collect::<Vec<_>>()
    );
}
fn mark3(label: &str, rows: &[(usize, usize, u32)]) {
    println!(
        "{} {:?}",
        label,
        rows.iter()
            .map(|&(i, j, d)| [i, j, d as usize])
            .collect::<Vec<_>>()
    );
}

fn main() {
    use std::io::{self, Read};
    let mut input = io::stdin().lock();
    let mut word = [0u8; 4];
    let [w, h, na, nb] = std::array::from_fn(|_| {
        input.read_exact(&mut word).unwrap();
        u32::from_le_bytes(word) as usize
    });
    assert!(matches!((w, h), (256, 144) | (160, 90)));
    assert!((1..=300).contains(&na) && (1..=300).contains(&nb));
    let mut load = |count: usize| {
        let mut times = vec![0; count];
        let mut pixels = vec![0; count * w * h * 3 / 2];
        let mut thumbs = vec![0; count * STRIDE];
        for t in &mut times {
            let mut v = [0u8; 8];
            input.read_exact(&mut v).unwrap();
            *t = i64::from_le_bytes(v);
        }
        assert!(times.windows(2).all(|p| p[0] < p[1]));
        input.read_exact(&mut pixels).unwrap();
        input.read_exact(&mut thumbs).unwrap();
        (times, pixels, thumbs)
    };
    let data = [load(na), load(nb)];
    assert_eq!(input.read(&mut word).unwrap(), 0);
    let sources = [0, 1].map(|k| regional::Source {
        times: &data[k].0,
        pictures: &data[k].1,
        thumbnails: &data[k].2,
        sound: None,
    });
    let mut pairs = vec![Pair::default(); na.min(nb)];
    let mut stats = [0; 8];
    let pass = regional::Pass {
        sources,
        width: w,
        height: h,
        shared: false,
        stats: &mut stats,
    };
    let n = compare(
        sources[0].thumbnails,
        sources[1].thumbnails,
        sources.map(|s| s.times),
        126,
        &mut pairs,
        None,
        None,
        Some(pass),
    )
    .unwrap();
    let rows = pairs[..n]
        .iter()
        .map(|p| {
            [
                p.reference,
                p.candidate,
                p.distance,
                p.left_step,
                p.right_step,
                p.run,
            ]
        })
        .collect::<Vec<_>>();
    println!("final {rows:?}");
}
