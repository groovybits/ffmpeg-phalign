// SPDX-License-Identifier: LGPL-2.1-or-later
//! Three-pair, diagnostic-only chroma check for the generated 256x144 cases.
//! Records contain two LE u32 indices, then A and B as planar 8-bit YUV420.
use std::collections::VecDeque;
use std::io::{self, BufRead, Write};

const W: usize = 256;
const H: usize = 144;
const CW: usize = W / 2;
const CH: usize = H / 2;
const Y: usize = W * H;
const UV: usize = CW * CH;
const UNIT: i32 = 4 * 9;
const LIMIT: i32 = 10 * UNIT;
type Motion = (i32, i32);

struct Picture {
    bytes: Vec<u8>,
    sums: Vec<i32>,
}

impl Picture {
    fn new(bytes: Vec<u8>) -> Self {
        let mut sums = vec![0; UV * 2];
        for (p, row) in sums.chunks_mut(CW).enumerate() {
            if p % CH >= CH - 2 {
                continue;
            }
            let start = Y + p * CW;
            for (x, sum) in row[..CW - 2].iter_mut().enumerate() {
                for dy in 0..3 {
                    let i = start + x + dy * CW;
                    *sum += bytes[i..i + 3].iter().map(|&v| i32::from(v)).sum::<i32>();
                }
            }
        }
        Self { bytes, sums }
    }
    // Twice the displacement in chroma units is the luma displacement.
    // Keep four times each 3x3 sum, including half-sample positions.
    fn shifted(&self, at: usize, (x, y): Motion) -> i32 {
        let left = x.div_euclid(2);
        let top = y.div_euclid(2);
        let i = (at as i32 + top * CW as i32 + left) as usize;
        let h = x.rem_euclid(2) as usize;
        let v = y.rem_euclid(2) as usize * CW;
        self.sums[i] + self.sums[i + h] + self.sums[i + v] + self.sums[i + h + v]
    }
    fn outside(&self, at: usize, center: i32, sign: i32) -> i32 {
        let origin = Y + at - 2 * CW - 2;
        let mut gap = i32::MAX;
        for y in 0..7 {
            let start = origin + y * CW;
            for &pixel in &self.bytes[start..start + 7] {
                gap = gap.min((center - UNIT * i32::from(pixel)) * sign);
            }
        }
        gap
    }
}

fn estimate(before: &Picture, after: &Picture) -> Option<Motion> {
    let mut best = u32::MAX;
    let mut motion = None;
    for dy in -6..=6 {
        for dx in -6..=6 {
            let d = dy * W as i32 + dx;
            let mut loss = 0;
            // Same support at every displacement. Bound the contribution
            // of the independently moving foreground and shared graphics.
            for y in (6..H - 6).step_by(7) {
                for x in (6..W - 6).step_by(7) {
                    let p = (y * W + x) as i32;
                    let a = before.bytes[(p - d) as usize];
                    let b = after.bytes[(p + d) as usize];
                    loss += u32::from(a.abs_diff(b).min(32));
                }
            }
            if loss < best {
                best = loss;
                motion = Some((dx, dy));
            } else if loss == best {
                motion = None;
            }
        }
    }
    motion
}

struct Pair {
    index: [u32; 2],
    sides: [Picture; 2],
}

#[derive(Clone, Copy, Default, Debug, PartialEq)]
struct Peak {
    score: i32,
    sign: i32,
    plane: usize,
    x: usize,
    y: usize,
}

fn peak(trio: [&Pair; 3], motion: Motion) -> Peak {
    let mut best = Peak::default();
    for plane in 0..2 {
        for y in 3..CH - 5 {
            for x in 3..CW - 5 {
                let at = plane * UV + y * CW + x;
                let centers = [0, 1].map(|s| 4 * trio[1].sides[s].sums[at]);
                let delta = centers[1] - centers[0];
                if delta.abs() < LIMIT || delta.abs() <= best.score {
                    continue;
                }
                let movement = [0, 1].map(|s| {
                    let prev = trio[0].sides[s].shifted(at, (-motion.0, -motion.1));
                    let next = trio[2].sides[s].shifted(at, motion);
                    (centers[s] - prev, centers[s] - next)
                });
                for (a, b) in [(0, 1), (1, 0)] {
                    let sign = (centers[a] - centers[b]).signum();
                    let swing = (movement[a].0 * sign)
                        .min(movement[a].1 * sign)
                        .min(delta.abs());
                    let noise = movement[b].0.abs().max(movement[b].1.abs());
                    let temporal = swing - noise;
                    if temporal < LIMIT || temporal <= best.score {
                        continue;
                    }
                    let score = temporal.min(trio[1].sides[b].outside(at, centers[a], sign));
                    if score >= LIMIT && score > best.score {
                        best = Peak {
                            score,
                            sign: delta.signum(),
                            plane,
                            x,
                            y,
                        };
                    }
                }
            }
        }
    }
    best
}

fn check(mut input: impl BufRead, mut out: impl Write, control: Option<Motion>) -> io::Result<()> {
    let mut window = VecDeque::<Pair>::with_capacity(3);
    while !input.fill_buf()?.is_empty() {
        let mut ids = [0; 8];
        input.read_exact(&mut ids)?;
        let index = [0, 4].map(|p| u32::from_le_bytes(ids[p..p + 4].try_into().unwrap()));
        if let Some(old) = window.back() {
            if (0..2).any(|s| index[s] <= old.index[s]) {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "nonmonotonic index",
                ));
            }
            if (0..2).any(|s| index[s] - old.index[s] != 1) {
                window.clear();
            }
        }
        let mut picture = || -> io::Result<Picture> {
            let mut data = vec![0; Y + 2 * UV];
            input.read_exact(&mut data)?;
            Ok(Picture::new(data))
        };
        window.push_back(Pair {
            index,
            sides: [picture()?, picture()?],
        });
        if window.len() == 3 {
            let [i, j] = window[1].index;
            let motion = control.or_else(|| {
                let a = estimate(&window[0].sides[0], &window[2].sides[0])?;
                let b = estimate(&window[0].sides[1], &window[2].sides[1])?;
                (a == b).then_some(a)
            });
            if let Some((dx, dy)) = motion {
                let Peak {
                    score,
                    sign,
                    plane,
                    x,
                    y,
                } = peak([&window[0], &window[1], &window[2]], (dx, dy));
                writeln!(out, "{i} {j} 1 {dx} {dy} {score} {sign} {plane} {x} {y}")?;
            } else {
                writeln!(out, "{i} {j} 0 0 0 0 0 0 0 0")?;
            }
            window.pop_front();
        }
    }
    out.flush()
}

fn main() -> io::Result<()> {
    let control = match std::env::args().nth(1).as_deref() {
        Some("fixed") => Some((0, 0)),
        Some("panel") => Some((-5, -2)),
        Some("estimate") => None,
        _ => {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "expected fixed, panel or estimate",
            ))
        }
    };
    check(
        io::stdin().lock(),
        io::BufWriter::new(io::stdout().lock()),
        control,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    fn flat() -> Picture {
        Picture::new(vec![110; Y + 2 * UV])
    }
    fn mark(value: u8, side: usize) -> Pair {
        let mut data = vec![110; Y + 2 * UV];
        for r in 3..6 {
            data[Y + UV + r * CW + 3..Y + UV + r * CW + 6].fill(value);
        }
        let mut sides = [flat(), flat()];
        sides[side] = Picture::new(data);
        Pair {
            index: [0, 0],
            sides,
        }
    }
    #[test]
    fn paired_excursion_and_edge_guard() {
        let a = mark(110, 1);
        for (value, score) in [(119, 0), (120, 360), (100, 360), (50, 2160)] {
            for side in 0..2 {
                let mut b = mark(value, side);
                let p = peak([&a, &b, &a], (0, 0));
                assert_eq!(p.score, score);
                if score > 0 {
                    assert_eq!((p.plane, p.x, p.y), (1, 3, 3));
                    assert_eq!(
                        p.sign,
                        (i32::from(value) - 110).signum() * if side == 1 { 1 } else { -1 }
                    );
                }
                assert_eq!(peak([&a, &b, &b], (0, 0)).score, 0);
                let mut data = vec![110; Y + 2 * UV];
                data[Y + UV + 4 * CW + 4] = value;
                b.sides[1 - side] = Picture::new(data);
                assert_eq!(peak([&a, &b, &a], (0, 0)).score, 0);
            }
        }
    }
    #[test]
    fn motion_and_ties() {
        let pic = |dx: i32, dy: i32| {
            let mut data = vec![0; Y + 2 * UV];
            for (p, c) in data[..Y].iter_mut().enumerate() {
                let x = (p % W) as i32 - dx;
                let y = (p / W) as i32 - dy;
                *c = (x * x + 11 * y * y + 5 * x * y + 3 * x) as u8;
            }
            Picture::new(data)
        };
        assert_eq!(estimate(&flat(), &flat()), None);
        for d in [(0, 0), (-5, -2), (3, 5), (6, -6)] {
            assert_eq!(estimate(&pic(-d.0, -d.1), &pic(d.0, d.1)), Some(d));
        }
    }
    #[test]
    fn signed_half_samples() {
        let mut p = flat();
        for (i, sum) in p.sums.iter_mut().enumerate() {
            *sum = i as i32;
        }
        let location = UV + 3 * CW + 3;
        for dx in -6..=6 {
            for dy in -6..=6 {
                let expected = 4 * location as i32 + 2 * (dy * CW as i32 + dx);
                assert_eq!(p.shifted(location, (dx, dy)), expected);
            }
        }
    }
    #[test]
    fn gaps_and_malformed_input() {
        let mut rows = Vec::new();
        for (i, j) in [(0u32, 0u32), (1, 1), (3, 2), (4, 3), (5, 4), (6, 8)] {
            rows.extend(i.to_le_bytes());
            rows.extend(j.to_le_bytes());
            rows.resize(rows.len() + 2 * (Y + 2 * UV), 0);
        }
        let mut output = Vec::new();
        check(rows.as_slice(), &mut output, None).unwrap();
        assert_eq!(output, b"4 3 0 0 0 0 0 0 0 0\n");
        assert!(check(&rows[..rows.len() - 1], io::sink(), None).is_err());
        rows.extend([0; 8]);
        assert_eq!(
            check(rows.as_slice(), io::sink(), None).unwrap_err().kind(),
            io::ErrorKind::InvalidData
        );
    }
}
