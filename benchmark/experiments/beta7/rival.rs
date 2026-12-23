// SPDX-License-Identifier: LGPL-2.1-or-later
//! Diagnostic only. Compare one timing hypothesis against actual nearby rivals.
//! No rank, threshold or interpolation result here changes a matcher output.
use std::io::{self, Read};

const RADIUS: usize = 16;
type Index = (usize, usize);
type Frame = Vec<[i32; 3]>;

fn reduce(raw: &[u8], w: usize, h: usize) -> Frame {
    let pixels = w * h;
    assert_eq!(raw.len(), pixels * 3 / 2);
    // Each 4x4 cell has 16 luma samples and four samples of each chroma
    // plane. Give chroma half as much amplitude as luma. Repeat the last
    // pair of lines if the height is 2 modulo 4.
    let mut out = Vec::new();
    for y in (0..h).step_by(4) {
        for x in (0..w).step_by(4) {
            let mut val = [0_i32; 3];
            for row in [y, (y + 2).min(h - 2)] {
                for col in [x, x + 2] {
                    let pos = row * w + col;
                    let uv = pixels + (row / 2) * (w / 2) + col / 2;
                    val[0] += i32::from(raw[pos])
                        + i32::from(raw[pos + 1])
                        + i32::from(raw[pos + w])
                        + i32::from(raw[pos + w + 1]);
                    val[1] += 2 * i32::from(raw[uv]);
                    val[2] += 2 * i32::from(raw[uv + pixels / 4]);
                }
            }
            out.push(val);
        }
    }
    out
}

fn residual(a: &Frame, b: &Frame) -> Frame {
    a.iter()
        .zip(b)
        .map(|(x, y)| std::array::from_fn(|k| x[k] - y[k]))
        .collect()
}

fn nearby(anchors: &[Index], (i, j): Index) -> Vec<Index> {
    let n = anchors.partition_point(|&(x, _)| x < i);
    if n == 0 || n == anchors.len() || anchors[n - 1].1 >= j || anchors[n].1 <= j {
        return vec![];
    }
    let same = |&&(x, y): &&Index| x + j == i + y && x.abs_diff(i) <= RADIUS;
    let left: Vec<_> = anchors[..n]
        .iter()
        .rev()
        .take_while(same)
        .take(4)
        .copied()
        .collect();
    let right: Vec<_> = anchors[n..]
        .iter()
        .take_while(same)
        .take(4)
        .copied()
        .collect();
    if left.is_empty() || right.is_empty() {
        return vec![];
    }
    left.into_iter().chain(right).collect()
}

// Compare 8x8 patches at the same spatial location. The signs of nearby
// residuals may differ. Record only excursions beyond the full envelope.
fn excursion(r: &Frame, controls: &[Frame], stride: usize) -> bool {
    for y in 0..r.len() / stride - 1 {
        for x in 0..stride - 1 {
            let p = y * stride + x;
            for k in 0..3 {
                let sum =
                    |f: &Frame| f[p][k] + f[p + 1][k] + f[p + stride][k] + f[p + stride + 1][k];
                let v = sum(r);
                let unit = if k == 0 { 64 } else { 32 };
                if v.abs() <= 8 * unit {
                    continue;
                }
                let bound = controls
                    .iter()
                    .map(|f| sum(f) * v.signum())
                    .max()
                    .unwrap_or(0)
                    .max(0);
                if v.abs() > bound + 8 * unit && v.abs() > 2 * bound {
                    return true;
                }
            }
        }
    }
    false
}

// For a rival with displacement d from the proposed picture, the squared
// error difference is ||d||² + 2(r-c)·d. c is zero or a measured residual
// from a surrounding match. Check the worst such perturbation per rival.
fn probe(a: &[Frame], b: &[Frame], anchors: &[Index], ij: Index, stride: usize) -> [i64; 6] {
    let (i, j) = ij;
    let support = nearby(anchors, ij);
    let controls: Vec<_> = support
        .iter()
        .map(|&(u, v)| residual(&a[u], &b[v]))
        .collect();
    let center = residual(&a[i], &b[j]);
    let mut nearest = true;
    let mut robust = true;
    let mut margin = true;
    let mut ratio = true;
    let mut tie = false;
    let total: i64 = center
        .iter()
        .flatten()
        .map(|&x| i64::from(x) * i64::from(x))
        .sum();
    for (deck, pos, sign) in [(a, i, 1_i64), (b, j, -1)] {
        let lo = pos.saturating_sub(RADIUS);
        let hi = (pos + RADIUS).min(deck.len() - 1);
        for idx in lo..=hi {
            if idx == pos {
                continue;
            }
            let mut energy = 0_i64;
            let mut cross = 0_i64;
            let mut offsets = [0_i64; 8];
            for p in 0..center.len() {
                for k in 0..3 {
                    let d = sign * i64::from(deck[idx][p][k] - deck[pos][p][k]);
                    if d == 0 {
                        continue;
                    }
                    energy += d * d;
                    cross += i64::from(center[p][k]) * d;
                    for (s, c) in controls.iter().enumerate() {
                        offsets[s] += i64::from(c[p][k]) * d;
                    }
                }
            }
            let delta = energy + 2 * cross;
            let worst = delta - 2 * offsets.into_iter().max().unwrap().max(0);
            tie |= energy == 0;
            ratio &= delta > total;
            nearest &= delta > 0;
            robust &= worst > 0;
            margin &= 2 * worst > energy;
        }
    }
    let enough = controls.len() >= 4;
    // A tie always fails. No proposal supplies context for another.
    let patch = excursion(&center, &controls, stride);
    [
        controls.len() as i64,
        ratio as i64,
        nearest as i64,
        (enough && robust && !tie) as i64,
        (enough && margin && !tie) as i64,
        patch as i64,
    ]
}

// An 8x8 average can cancel opposite signs along a boundary. Look at lines
// covering eight luma pixels on each of the three original planes instead.
fn ridge(a: &[Vec<u8>], b: &[Vec<u8>], anchors: &[Index], pos: Index, w: usize, h: usize) -> u8 {
    let (i, _) = pos;
    let next = anchors.partition_point(|&(x, _)| x < i);
    if next == 0 || next == anchors.len() {
        return 7;
    }
    let prev = anchors[next - 1];
    let after = anchors[next];
    let mut mask = 0;
    let diff = |(x, y): Index, k: usize| i32::from(a[x][k]) - i32::from(b[y][k]);
    for (c, (start, width, height, n)) in [
        (0, w, h, 8),
        (w * h, w / 2, h / 2, 4),
        (w * h * 5 / 4, w / 2, h / 2, 4),
    ]
    .into_iter()
    .enumerate()
    {
        'rows: for y in 0..height {
            for x in 0..width {
                let at = start + y * width + x;
                let v = diff(pos, at);
                if v.abs() < 8 {
                    continue;
                }
                let sign = v.signum();
                'line: for step in [1, width] {
                    if (step == 1 && x + n > width) || (step == width && y + n > height) {
                        continue;
                    }
                    let mut sum = 0;
                    for t in 0..n {
                        let val = sign * diff(pos, at + t * step);
                        if val < 8 {
                            continue 'line;
                        }
                        sum += val;
                    }
                    if sum <= 12 * n as i32 {
                        continue;
                    }
                    for reference in [prev, after] {
                        let base: i32 = (0..n).map(|t| sign * diff(reference, at + t * step)).sum();
                        if sum <= base + 8 * n as i32 {
                            continue 'line;
                        }
                    }
                    mask |= 1 << c;
                    break 'rows;
                }
            }
        }
    }
    mask
}

fn read_u32(r: &mut impl Read) -> usize {
    let mut bytes = [0; 4];
    r.read_exact(&mut bytes).unwrap();
    u32::from_le_bytes(bytes) as usize
}

fn main() {
    let mut input = io::stdin().lock();
    let [w, h, na, nb, n, k] = std::array::from_fn(|_| read_u32(&mut input));
    assert!(w >= 8 && h >= 8 && w <= 320 && h <= 180 && w % 4 == 0 && h % 2 == 0);
    assert!(
        (1..=300).contains(&na)
            && (1..=300).contains(&nb)
            && k <= 300
            && n <= 300
            && n + k <= na.min(nb)
    );
    let mut positions = |count| {
        (0..count)
            .map(|_| {
                let p = (read_u32(&mut input), read_u32(&mut input));
                assert!(p.0 < na && p.1 < nb);
                p
            })
            .collect::<Vec<_>>()
    };
    let anchors = positions(n);
    let queries = positions(k);
    let mut all: Vec<_> = anchors.iter().chain(&queries).copied().collect();
    all.sort();
    assert!(all.windows(2).all(|p| p[0].0 < p[1].0 && p[0].1 < p[1].1));
    let mut buf = vec![0; w * h * 3 / 2];
    let mut deck = |count| {
        (0..count)
            .map(|_| {
                input.read_exact(&mut buf).unwrap();
                buf.clone()
            })
            .collect::<Vec<_>>()
    };
    let raw_a = deck(na);
    let raw_b = deck(nb);
    let a: Vec<_> = raw_a.iter().map(|f| reduce(f, w, h)).collect();
    let b: Vec<_> = raw_b.iter().map(|f| reduce(f, w, h)).collect();
    assert_eq!(input.read(&mut buf[..1]).unwrap(), 0);
    let reverse: Vec<_> = anchors.iter().map(|&(i, j)| (j, i)).collect();
    let mut results = Vec::new();
    for &(i, j) in &queries {
        let row = probe(&a, &b, &anchors, (i, j), w / 4);
        assert_eq!(row, probe(&b, &a, &reverse, (j, i), w / 4));
        let change = ridge(&raw_a, &raw_b, &anchors, (i, j), w, h);
        assert_eq!(change, ridge(&raw_b, &raw_a, &reverse, (j, i), w, h));
        let mut extended = row.to_vec();
        extended.push(change as i64);
        results.push(extended);
    }
    println!("{results:?}");
}

#[cfg(test)]
mod tests {
    use super::*;
    fn deck(values: &[i32]) -> Vec<Frame> {
        values
            .iter()
            .map(|v| vec![[16 * v, 1024, 1024]; 4])
            .collect()
    }
    fn run(a: &[Frame], b: &[Frame]) -> [i64; 6] {
        probe(a, b, &[(0, 0), (1, 1), (3, 3), (4, 4)], (2, 2), 2)
    }

    #[test]
    fn stable_error_can_be_close_without_a_twofold_gap() {
        let a = deck(&[0, 20, 37, 52, 68]);
        let b = deck(&[6, 26, 43, 58, 74]);
        let answer = run(&a, &b);
        assert_eq!(answer, run(&b, &a));
        assert_eq!(answer, [4, 1, 1, 1, 0, 0]);
        let closer = deck(&[0, 20, 37, 51, 68]);
        let encoded = deck(&[6, 26, 43, 57, 74]);
        assert_eq!(run(&closer, &encoded), [4, 0, 1, 1, 0, 0]);
    }

    #[test]
    fn an_exact_repeat_is_ambiguous() {
        let a = deck(&[0, 20, 37, 52, 37]);
        let b = deck(&[0, 20, 37, 52, 68]);
        assert_eq!(run(&a, &b), [4, 0, 0, 0, 0, 0]);
    }

    #[test]
    fn one_neighbor_can_reverse_a_win() {
        let a = deck(&[0, 20, 37, 52, 68]);
        let b = deck(&[0, 31, 37, 52, 68]);
        let scores = run(&a, &b);
        assert_eq!(&scores[1..5], &[1, 1, 0, 0]);
    }

    #[test]
    fn missing_or_shifted_support_cannot_confirm() {
        assert!(nearby(&[(0, 0), (1, 1), (4, 5)], (2, 2)).is_empty());
        assert!(nearby(&[(0, 0), (21, 21)], (20, 20)).is_empty());
        let a = deck(&[0, 20, 37, 52, 68]);
        assert_eq!(&probe(&a, &a, &[(1, 1), (3, 3)], (2, 2), 2)[3..5], &[0, 0]);
    }

    #[test]
    fn coherent_chroma_change_blocks_a_clean_luma_match() {
        let a = deck(&[0, 20, 37, 52, 68]);
        let mut b = a.clone();
        for cell in &mut b[2] {
            cell[1] += 8 * 12;
        }
        assert_eq!(run(&a, &b)[5], 1);
    }

    #[test]
    fn bottom_edge_uses_last_two_rows() {
        let mut raw = vec![128; 8 * 10 * 3 / 2];
        raw[8 * 9 + 7] = 255;
        let cells = reduce(&raw, 8, 10);
        assert_eq!(cells.len(), 6);
        assert_eq!(cells[5], [2048 + 2 * 127, 1024, 1024]);
    }

    #[test]
    fn one_column_on_chroma_survives_cancellation() {
        let a = vec![vec![128; 16 * 16 * 3 / 2]; 3];
        let mut b = a.clone();
        for y in 0..4 {
            let pos = 320 + 8 * y + 3;
            b[1][pos] += 16;
            b[1][pos + 1] -= 16;
        }
        let points = [(0, 0), (2, 2)];
        assert_eq!(ridge(&a, &b, &points, (1, 1), 16, 16), 4);
        assert_eq!(ridge(&b, &a, &points, (1, 1), 16, 16), 4);
        b[0] = b[1].clone();
        assert_eq!(ridge(&a, &b, &points, (1, 1), 16, 16), 0);
    }

    #[test]
    fn no_wrap_across_the_scan_line() {
        let a = vec![vec![128; 16 * 16 * 3 / 2]; 3];
        let mut b = a.clone();
        b[1][12..20].fill(158);
        assert_eq!(ridge(&a, &b, &[(0, 0), (2, 2)], (1, 1), 16, 16), 0);
        b[1][8..16].fill(158);
        assert_eq!(ridge(&a, &b, &[(0, 0), (2, 2)], (1, 1), 16, 16), 1);
    }
}
