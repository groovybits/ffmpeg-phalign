// SPDX-License-Identifier: LGPL-2.1-or-later
//! Read five consecutive 256x144 YUV420p pictures from each side per trial.
//! All windows come from decoded pictures. No labels, offsets or edit times.
use std::io::{self, Read};
const W: usize = 256;
const H: usize = 144;
const Y: usize = W * H;
const SIZE: usize = Y * 3 / 2;
const AREA: i32 = 9;
const RANGE: isize = 6;

fn squares(plane: &[u8], w: usize) -> Vec<i16> {
    let mut sums = vec![0i16; plane.len()];
    for y in 1..plane.len() / w - 1 {
        let mut a = 0;
        let mut b = 0;
        for x in 0..w {
            let i = w * y + x;
            let c = i16::from(plane[i - w]) + i16::from(plane[i]) + i16::from(plane[i + w]);
            if x >= 2 {
                sums[i - 1] = a + b + c;
            }
            a = b;
            b = c;
        }
    }
    sums
}

type Track = [Vec<i16>; 5];

fn differences(a: &Track, b: &Track) -> Track {
    std::array::from_fn(|k| a[k].iter().zip(&b[k]).map(|(x, y)| y - x).collect())
}

// Strongest same-polarity mean difference on the same channel. A nearby
// peak may support the central peak even when it has moved since the last frame.
fn support(d: &Track, w: usize) -> [i32; 6] {
    let mut best = [0; 6];
    let h = d[0].len() / w;
    for (p, &v) in d[2].iter().enumerate() {
        let amp = i32::from(v.abs());
        best[0] = best[0].max(amp);
        if amp < 12 * AREA {
            continue;
        }
        let sign = i32::from(v.signum());
        let here = |t: usize| sign * i32::from(d[t][p]);
        best[1] = best[1].max(amp.min(here(1)).min(here(3)));
        let y = p / w;
        let x = p % w;
        let mut nearby = amp;
        for t in [1, 3] {
            let mut m = 0;
            for row in y.saturating_sub(6)..=(y + 6).min(h - 1) {
                let start = row * w + x.saturating_sub(6);
                let end = row * w + (x + 6).min(w - 1);
                for &s in &d[t][start..=end] {
                    m = m.max(sign * i32::from(s));
                }
            }
            nearby = nearby.min(m);
        }
        best[2] = best[2].max(nearby);
        if nearby < 12 * AREA {
            continue;
        }
        // Use only true constant-velocity tracks through the patch. A static
        // residual at one point cannot vote unless the trajectory has contrast.
        for dy in -RANGE..=RANGE {
            for dx in -RANGE..=RANGE {
                if dx == 0 && dy == 0 {
                    continue;
                }
                if x <= dx.unsigned_abs()
                    || x + dx.unsigned_abs() + 1 >= w
                    || y <= dy.unsigned_abs()
                    || y + dy.unsigned_abs() + 1 >= h
                {
                    continue;
                }
                let step = dy * w as isize + dx;
                let left = (p as isize - step) as usize;
                let right = (p as isize + step) as usize;
                let before = sign * i32::from(d[1][left]);
                let after = sign * i32::from(d[3][right]);
                let aligned = amp.min(before).min(after);
                best[3] = best[3].max(aligned);
                let against = sign * i32::from(d[1][right] + d[3][left]);
                let gain = before + after - against;
                if gain >= 12 * AREA {
                    best[4] = best[4].max(aligned);
                }
                if gain >= 24 * AREA {
                    best[5] = best[5].max(aligned);
                }
            }
        }
    }
    best
}

#[derive(Default, Clone, Copy)]
struct Fit {
    count: i64,
    dv: i64,
    dd: i64,
    vv: i64,
    next: i64,
    prev: i64,
    nn: i64,
    pp: i64,
    np: i64,
}

impl Fit {
    fn add(&mut self, delta: i64, next: i64, prev: i64) {
        let speed = next - prev;
        self.count += 1;
        self.dv += delta * speed;
        self.dd += delta * delta;
        self.vv += speed * speed;
        self.next += delta * next;
        self.prev += delta * prev;
        self.nn += next * next;
        self.pp += prev * prev;
        self.np += next * prev;
    }
    fn values(self) -> [f64; 7] {
        let dot = self.dv as f64;
        let v = self.vv as f64;
        let d = self.dd as f64;
        let det = self.nn as f64 * self.pp as f64 - (self.np as f64).powi(2);
        let next =
            (self.next as f64 * self.pp as f64 - self.prev as f64 * self.np as f64) / det.max(1.);
        let prev =
            (self.prev as f64 * self.nn as f64 - self.next as f64 * self.np as f64) / det.max(1.);
        let explained = (next * self.next as f64 + prev * self.prev as f64) / d.max(1.);
        [
            self.count as f64,
            4. * dot / v.max(1.),
            dot / (v * d).max(1.).sqrt(),
            2. * next,
            2. * prev,
            explained,
            (d / (self.count as f64).max(1.)).sqrt() / 9.,
        ]
    }
}

fn fit(a: &Track, b: &Track, d: &Track) -> ([Fit; 4], [f64; 3]) {
    let mut fits = [Fit::default(); 4];
    let mut energy = [0i64; 3];
    for t in 1..=3 {
        for p in 0..a[0].len() {
            let delta = i64::from(d[t][p]);
            energy[t - 1] += delta * delta;
            let va = i64::from(a[t + 1][p] - a[t - 1][p]);
            let vb = i64::from(b[t + 1][p] - b[t - 1][p]);
            if va * vb <= 0 || (va + vb).abs() < 40 * 9 {
                continue;
            }
            let center = |k: usize| i64::from(a[k][p] + b[k][p]);
            let next = center(t + 1) - center(t);
            let prev = center(t - 1) - center(t);
            fits[t - 1].add(delta, next, prev);
            fits[3].add(delta, next, prev);
        }
    }
    (
        fits,
        energy.map(|s| (s as f64 / ((W - 2) * (H - 2)) as f64).sqrt() / 9.),
    )
}

#[derive(Clone, Copy, Default)]
struct Echo {
    n: i64,
    xx: i64,
    xy: i64,
    yy: i64,
    direct: i64,
    dd: i64,
}

impl Echo {
    fn add(&mut self, x: i64, y: i64, d: i64) {
        self.n += 1;
        self.xx += x * x;
        self.xy += x * y;
        self.yy += y * y;
        self.direct += x * d;
        self.dd += d * d;
    }
    fn stats(self) -> [f64; 5] {
        let (xx, xy, yy) = (self.xx as f64, self.xy as f64, self.yy as f64);
        [
            self.n as f64,
            xy / xx.max(1.),
            xy / (xx * yy).max(1.).sqrt(),
            self.direct as f64 / xx.max(1.),
            self.direct as f64 / (xx * self.dd as f64).max(1.).sqrt(),
        ]
    }
}

// Look for a small step toward the next (or previous) picture before
// the same place in the other input starts moving. Subtract stable bias.
fn echo(a: &Track, b: &Track) -> Vec<f64> {
    let mut out = Vec::new();
    for (src, dst) in [(a, b), (b, a)] {
        for direction in [-1, 1] {
            let mut sub = [Echo::default(); 4];
            for t in 1..=3 {
                let p = (t as isize - direction) as usize;
                let q = (t as isize + direction) as usize;
                for k in 0..src[0].len() {
                    let step = i64::from(src[q][k] - src[t][k]);
                    if step.abs() < 32 * 9 || (src[t][k] - src[p][k]).abs() > 4 * 9 {
                        continue;
                    }
                    let movement = i64::from(dst[q][k] - dst[p][k]);
                    if step * movement <= 0
                        || 2 * movement.abs() < step.abs()
                        || movement.abs() > 2 * step.abs()
                    {
                        continue;
                    }
                    let now = i64::from(dst[t][k] - src[t][k]);
                    let diff = now - i64::from(dst[p][k] - src[p][k]);
                    sub[t - 1].add(step, diff, now);
                    sub[3].add(step, diff, now);
                }
            }
            for x in sub {
                out.extend(x.stats());
            }
        }
    }
    out
}

// Compare support at the exact location and inside a small search window.
// Require change in the neighborhood to ignore stationary decoding errors.
fn locate(d: &Track, w: usize) -> Vec<f64> {
    let mut best = [(0, 0, 0, 0); 3];
    let h = d[0].len() / w;
    for (p, &v) in d[2].iter().enumerate() {
        let amp = i32::from(v.abs());
        if amp < 14 * AREA {
            continue;
        }
        let sign = i32::from(v.signum());
        let y = p / w;
        let x = p % w;
        let fixed = amp
            .min(sign * i32::from(d[1][p]))
            .min(sign * i32::from(d[3][p]));
        let mut nearby = amp;
        let mut change = 0;
        for t in [1, 3] {
            let mut m = 0;
            for row in y.saturating_sub(6)..=(y + 6).min(h - 1) {
                for col in x.saturating_sub(6)..=(x + 6).min(w - 1) {
                    let off = row * w + col;
                    m = m.max(sign * i32::from(d[t][off]));
                    if row.abs_diff(y) <= 2 && col.abs_diff(x) <= 2 {
                        change = change.max(i32::from(d[t][off] - d[2][off]).abs());
                    }
                }
            }
            nearby = nearby.min(m);
        }
        if change < 6 * AREA {
            continue;
        }
        for (k, score) in [amp, fixed, nearby].into_iter().enumerate() {
            let rank = (score, amp, x, y);
            best[k] = best[k].max(rank);
        }
    }
    let mut out = Vec::new();
    for (s, a, x, y) in best {
        out.extend([f64::from(s) / 9., f64::from(a) / 9., x as f64, y as f64]);
    }
    out
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut buf = vec![0; 10 * SIZE];
    while input.read(&mut buf[..1])? != 0 {
        input.read_exact(&mut buf[1..])?;
        let mut values = Vec::new();
        let mut extra = Vec::new();
        for (offset, length, w) in [(0, Y, W), (Y, Y / 4, W / 2), (Y + Y / 4, Y / 4, W / 2)] {
            let track = |s: usize| {
                std::array::from_fn(|t| {
                    let at = (5 * s + t) * SIZE + offset;
                    squares(&buf[at..at + length], w)
                })
            };
            let (a, b) = (track(0), track(1));
            let d = differences(&a, &b);
            extra.extend(locate(&d, w));
            if offset == 0 {
                extra.extend(echo(&a, &b));
            }
            values.extend(support(&d, w).map(|k| f64::from(k) / 9.));
            if offset == 0 {
                let (fits, noise) = fit(&a, &b, &d);
                values.extend(noise);
                for f in fits {
                    values.extend(f.values());
                }
            }
        }
        values.extend(extra);
        println!(
            "{}",
            values
                .iter()
                .map(|v| format!("{v:.6}"))
                .collect::<Vec<_>>()
                .join(" ")
        );
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn full_scale_and_edges() {
        let p = squares(&[255; 25], 5);
        for (i, &v) in p.iter().enumerate() {
            let inside = (1..4).contains(&(i % 5)) && (1..4).contains(&(i / 5));
            assert_eq!(v, if inside { 2295 } else { 0 });
        }
    }

    #[test]
    fn stationary_error_and_single_pulse() {
        let mut d: Track = std::array::from_fn(|_| vec![0; 17 * 17]);
        for frame in &mut d {
            frame[144] = 900;
        }
        assert_eq!(locate(&d, 17), vec![0.; 12]);
        d[1][144] = 0;
        d[3][144] = 0;
        let scores = locate(&d, 17);
        assert_eq!(scores[0], 100.);
        assert_eq!(scores[8], 0.);
    }

    #[test]
    fn a_moving_patch_needs_both_neighbors_and_the_same_sign() {
        for sign in [-1, 1] {
            let mut d: Track = std::array::from_fn(|_| vec![0; 17 * 17]);
            for (t, x) in [(1, 4), (2, 8), (3, 12)] {
                d[t][8 * 17 + x] = 270 * sign;
            }
            let scores = locate(&d, 17);
            assert_eq!(scores[4], 0.);
            assert_eq!(&scores[8..], &[30., 30., 8., 8.]);
            assert_eq!(support(&d, 17)[5], 270);
            d[1][8 * 17 + 4] *= -1;
            assert_eq!(locate(&d, 17)[8], 0.);
        }
    }

    #[test]
    fn separate_previous_and_next() {
        for sign in [-1, 1] {
            let mut model = Fit::default();
            model.add(5 * sign, 200, 0);
            model.add(0, 0, 200);
            let fields = model.values();
            assert_eq!(fields[3], 0.05 * sign as f64);
            assert_eq!(fields[4], 0.);
            assert_eq!(fields[5], 1.);
        }
    }

    #[test]
    fn echo_subtracts_the_local_bias() {
        let a: Track = std::array::from_fn(|n| vec![if n > 2 { 900 } else { 0 }]);
        let mut b = a.clone();
        for f in &mut b {
            f[0] += 18;
        }
        b[2][0] += 45;
        let scores = echo(&a, &b);
        assert_eq!(&scores[25..30], &[1., 0.05, 1., 0.07, 1.]);
        assert_eq!(echo(&a, &a)[26], 0.);
    }
}
