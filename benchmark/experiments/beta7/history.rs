// SPDX-License-Identifier: LGPL-2.1-or-later
//! Reference implementation for the bounded, five-pair picture screen.
//! Inputs are paired YUV420p pictures. No labels, coordinates, or edit hints.
use std::io::{self, Read};

const W: usize = 256;
const H: usize = 144;
const SIZE: usize = W * H * 3 / 2;
const PAIRS: usize = 5;
type Peaks = [i32; 7];
type Residual = [[i32; 64]; PAIRS];

fn growth(value: [i32; PAIRS]) -> i32 {
    let [x, mut a, mut b, mut c, mut d] = value;
    // Four neighboring measurements, upper middle. The larger member
    // of each sorted pair competes with the smaller member of the other.
    if a > b {
        std::mem::swap(&mut a, &mut b);
    }
    if c > d {
        std::mem::swap(&mut c, &mut d);
    }
    x - b.min(d).max(a.max(c))
}

fn transform(v: &mut [i32]) {
    assert!(v.len().is_power_of_two());
    let mut width = 1;
    while width < v.len() {
        for block in v.chunks_exact_mut(2 * width) {
            let (left, right) = block.split_at_mut(width);
            for (a, b) in left.iter_mut().zip(right) {
                (*a, *b) = (*a + *b, *a - *b);
            }
        }
        width *= 2;
    }
}

fn block(residual: &mut Residual, n: usize) -> Peaks {
    let mut out = [0; 7];
    let mut sums = [0; PAIRS];
    for k in 0..n {
        let values = std::array::from_fn(|t| residual[t][k].abs());
        for (sum, v) in sums.iter_mut().zip(values) {
            *sum += v;
        }
        let diff = growth(values);
        out[5] += i32::from(diff >= 2);
        out[6] += i32::from(diff >= 3);
    }
    out[1] = sums[0];
    out[3] = growth(sums).max(0);
    for row in residual.iter_mut() {
        transform(&mut row[..n]);
    }
    out[0] = residual[0][0].abs();
    for k in 0..n {
        let value = growth(std::array::from_fn(|t| residual[t][k].abs()));
        let slot = if k == 0 { 2 } else { 4 };
        out[slot] = out[slot].max(value);
    }
    out.map(|x| x * (64 / n) as i32)
}

fn inspect(frames: &[u8]) -> Option<[Peaks; 3]> {
    if frames.len() != SIZE * 2 * PAIRS {
        return None;
    }
    let mut peaks = [[0; 7]; 3];
    let y = W * H;
    for (p, (base, scale)) in peaks.iter_mut().zip([(0, 1), (y, 2), (y + y / 4, 2)]) {
        let (w, h, side) = (W / scale, H / scale, 8 / scale);
        for top in (0..=h - side).step_by(side / 2) {
            for left in (0..=w - side).step_by(side / 2) {
                let mut residual = [[0; 64]; PAIRS];
                for (t, patch) in residual.iter_mut().enumerate() {
                    for v in 0..side {
                        let at = t * SIZE * 2 + base + (top + v) * w + left;
                        for u in 0..side {
                            patch[v * side + u] =
                                i32::from(frames[at + u]) - i32::from(frames[at + u + SIZE]);
                        }
                    }
                }
                for (peak, sample) in p.iter_mut().zip(block(&mut residual, side * side)) {
                    *peak = (*peak).max(sample);
                }
            }
        }
    }
    Some(peaks)
}

// Check straight features that occupy too little of a square to change its
// average. Observe a 12-pixel span in four orientations, both signs.
fn streaks(frames: &[u8]) -> [i32; 3] {
    let mut best = [0; 3];
    let y = W * H;
    for (out, (base, scale)) in best.iter_mut().zip([(0, 1), (y, 2), (y + y / 4, 2)]) {
        let (w, h, n) = (W / scale, H / scale, 12 / scale);
        let mut mask = vec![0i8; w * h];
        for (k, v) in mask.iter_mut().enumerate() {
            let diff = |t: usize| {
                let pos = t * 2 * SIZE + base + k;
                i32::from(frames[pos]) - i32::from(frames[pos + SIZE])
            };
            if growth(std::array::from_fn(|t| diff(t).abs())) >= 3 {
                *v = diff(0).signum() as i8;
            }
        }
        for (dx, dy, step) in [(1, 0, 1), (0, 1, w), (1, 1, w + 1), (1, 1, w - 1)] {
            for top in 0..h - (n - 1) * dy {
                for left in 0..w - (n - 1) * dx {
                    let pos = top * w + left + if step == w - 1 { n - 1 } else { 0 };
                    let mut positive = 0;
                    let mut negative = 0;
                    for k in 0..n {
                        match mask[pos + k * step] {
                            1 => positive += 1,
                            -1 => negative += 1,
                            _ => {}
                        }
                    }
                    *out = (*out).max(positive.max(negative) * scale as i32);
                }
            }
        }
    }
    best
}

#[test]
fn narrow_vertical_and_diagonal_changes() {
    let mut buf = vec![0; SIZE * 2 * PAIRS];
    assert_eq!(streaks(&buf), [0, 0, 0]);
    for k in 0..12 {
        buf[(H - 12 + k) * W + W - 1] = 7;
        buf[SIZE + (30 + k) * W + 23 - k] = 7;
    }
    for k in 0..6 {
        buf[W * H + (10 + k) * (W / 2) + k] = 5;
        buf[SIZE * 2 - 6 + k] = 5;
    }
    assert_eq!(streaks(&buf), [12, 12, 12]);
    for t in 1..PAIRS {
        buf.copy_within(..2 * SIZE, t * 2 * SIZE);
    }
    assert_eq!(streaks(&buf), [0, 0, 0]);
}

fn main() {
    let mut bytes = vec![0; SIZE * 2 * PAIRS];
    let mut stdin = io::stdin().lock();
    stdin.read_exact(&mut bytes).unwrap();
    assert_eq!(stdin.read(&mut [0]).unwrap(), 0);
    let peaks = inspect(&bytes).unwrap();
    let lines = streaks(&bytes);
    println!("[{:?},{:?}]", peaks, lines);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn order_statistic_with_ties() {
        for i in 0..625 {
            let v = [0, i % 5, i / 5 % 5, i / 25 % 5, i / 125 % 5];
            let mut sorted = v;
            sorted[1..].sort_unstable();
            assert_eq!(growth(v), -sorted[3]);
        }
    }

    #[test]
    fn alternating_signs_and_persistent_texture() {
        for n in [16, 64] {
            let mut data = [[0; 64]; PAIRS];
            data[0].fill(-3);
            data[1].fill(255);
            assert_eq!(block(&mut data, n), [192, 192, 192, 192, 0, 64, 64]);
            let mut data = [[0; 64]; PAIRS];
            for k in 0..n {
                data[0][k] = if k % 2 == 0 { 4 } else { -4 };
            }
            let mut repeated = [data[0]; PAIRS];
            assert_eq!(block(&mut data, n), [0, 256, 0, 256, 256, 64, 64]);
            assert_eq!(block(&mut repeated, n), [0, 256, 0, 0, 0, 0, 0]);
        }
    }

    #[test]
    fn malformed_input_and_last_pixel_of_each_plane() {
        let y = W * H;
        let mut data = vec![0; SIZE * 2 * PAIRS];
        assert!(inspect(&data[..data.len() - 1]).is_none());
        for (k, end) in [y, y + y / 4, SIZE].into_iter().enumerate() {
            for start in [0, SIZE] {
                data[start + end - 1] = 255;
                for (n, p) in inspect(&data).unwrap().iter().enumerate() {
                    assert_eq!(
                        p[3],
                        if k != n {
                            0
                        } else if k == 0 {
                            255
                        } else {
                            1020
                        }
                    );
                }
                data[start + end - 1] = 0;
            }
        }
    }
}
