// SPDX-License-Identifier: LGPL-2.1-or-later
//! Prototype for reviewing aligned U/V planes, never for admitting a match.
//! Each record is two little-endian u32 picture indices, then A.U, A.V,
//! B.U, B.V as closely packed u8 planes. Only contiguous centers are emitted.
use std::io::{self, BufRead, Write};

#[derive(Clone, Copy)]
struct Grid {
    width: usize,
    height: usize,
    patch: usize,
}

impl Grid {
    fn area(self) -> usize {
        self.width * self.height
    }
    fn stride(self) -> usize {
        self.width + 1 - self.patch
    }

    fn sums(self, data: &[u8]) -> Vec<i32> {
        let mut out = Vec::with_capacity(4 * self.area());
        for plane in data.chunks_exact(self.area()) {
            for y in 0..=self.height - self.patch {
                for x in 0..self.stride() {
                    let mut sum = 0;
                    for row in y..y + self.patch {
                        let p = row * self.width + x;
                        sum += plane[p..p + self.patch]
                            .iter()
                            .map(|&v| i32::from(v))
                            .sum::<i32>();
                    }
                    out.push(sum);
                }
            }
        }
        out
    }
}

struct Pair {
    pos: [u32; 2],
    sums: Vec<i32>,
}

// Coordinates identify the strongest supporting patch, with stable ties
// across input swaps. A positive center means B has the higher code value.
#[derive(Default, Debug, Clone, Copy, PartialEq)]
struct Witness {
    rise: i32,
    delta: i32,
    plane: usize,
    x: usize,
    y: usize,
}

fn quiet(grid: Grid, trio: [&Pair; 3], offset: usize, x: usize, y: usize) -> bool {
    let stride = grid.stride();
    for row in y.saturating_sub(2)..=(y + 2).min(grid.height - grid.patch) {
        for col in x.saturating_sub(2)..=(x + 2).min(stride - 1) {
            let p = offset + row * stride + col;
            if trio[0].sums[p] != trio[1].sums[p] || trio[1].sums[p] != trio[2].sums[p] {
                return false;
            }
        }
    }
    true
}

fn review(grid: Grid, trio: [&Pair; 3]) -> [Witness; 3] {
    let mut best = [Witness::default(); 3];
    let unit = (grid.patch * grid.patch) as i32;
    let area = grid.stride() * (grid.height + 1 - grid.patch);
    for p in 0..2 * area {
        let delta = trio[1].sums[p + 2 * area] - trio[1].sums[p];
        if delta.abs() < 8 * unit {
            continue;
        }
        let a = trio.map(|v| v.sums[p]);
        let b = trio.map(|v| v.sums[p + 2 * area]);
        let rise = delta.abs() - (b[0] - a[0]).abs().max((b[2] - a[2]).abs());
        if rise < 8 * unit {
            continue;
        }
        let plane = p / area;
        let idx = p % area;
        let (x, y) = (idx % grid.stride(), idx / grid.stride());
        let mut flags = [true, false, false];
        for (active, other, off) in [(a, b, 2 * area), (b, a, 0)] {
            let motion = (other[1] - other[0]).abs().max((other[1] - other[2]).abs());
            if motion > 4 * unit {
                continue;
            }
            flags[2] |= delta.abs() >= 24 * unit && rise >= 12 * unit;
            flags[1] |= active[0] == active[2]
                && motion == 0
                && quiet(grid, trio, off + plane * area, x, y);
        }
        for (slot, hit) in best.iter_mut().zip(flags) {
            if hit && (rise, delta.abs()) > (slot.rise, slot.delta.abs()) {
                *slot = Witness {
                    rise,
                    delta,
                    plane,
                    x,
                    y,
                };
            }
        }
    }
    best
}

// At thumbnail scale, look for a coherent change without a minimum A-B
// distance. Compression can bring the altered patch closer to its reference.
// Use the weakest shift in a 2x2 patch, with ties in plane and raster order.
fn tile(grid: Grid, trio: [&Pair; 3]) -> Witness {
    let mut best = Witness::default();
    let area = grid.area();
    let w = grid.width;
    let shift = |p: usize| {
        if trio[0].sums[p] == trio[2].sums[p] {
            trio[1].sums[p] - trio[0].sums[p]
        } else {
            0
        }
    };
    let still = |p: usize| trio[0].sums[p] == trio[1].sums[p] && trio[1].sums[p] == trio[2].sums[p];
    for plane in 0..2 {
        for y in 0..grid.height - 1 {
            for x in 0..w - 1 {
                let pos = y * w + x;
                for side in 0..2 {
                    let current = (2 * side + plane) * area + pos;
                    let first = shift(current);
                    if first.abs() <= best.rise.max(1) {
                        continue;
                    }
                    let mut power = first.abs();
                    let other_plane = (2 * side + 1 - plane) * area + pos;
                    for idx in [0, 1, w, w + 1] {
                        if !still(other_plane + idx) {
                            power = 0;
                            break;
                        }
                        power = power.min(shift(current + idx) * first.signum());
                    }
                    if power <= best.rise.max(1) {
                        continue;
                    }
                    // Both planes in the other input must be stable through
                    // the surrounding two-sample border, clipped at the edge.
                    let offset = 2 * (1 - side) * area;
                    if !(y.saturating_sub(2)..=(y + 3).min(grid.height - 1)).all(|r| {
                        (x.saturating_sub(2)..=(x + 3).min(w - 1))
                            .all(|c| still(offset + r * w + c) && still(offset + area + r * w + c))
                    }) {
                        continue;
                    }
                    best = Witness {
                        rise: power,
                        delta: power * first.signum() * if side == 0 { -1 } else { 1 },
                        plane,
                        x,
                        y,
                    };
                }
            }
        }
    }
    best
}

fn inspect(grid: Grid, mut input: impl BufRead, mut out: impl Write) -> io::Result<()> {
    let mut window = std::collections::VecDeque::<Pair>::with_capacity(3);
    let mut bytes = vec![0; 4 * grid.area()];
    while !input.fill_buf()?.is_empty() {
        let mut ids = [0; 8];
        input.read_exact(&mut ids)?;
        input.read_exact(&mut bytes)?;
        let pos = [
            u32::from_le_bytes(ids[..4].try_into().unwrap()),
            u32::from_le_bytes(ids[4..].try_into().unwrap()),
        ];
        if let Some(last) = window.back() {
            if (0..2).any(|i| pos[i] <= last.pos[i]) {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "nonmonotonic map",
                ));
            }
            if (0..2).any(|i| pos[i] - last.pos[i] != 1) {
                window.clear();
            }
        }
        window.push_back(Pair {
            pos,
            sums: grid.sums(&bytes),
        });
        if window.len() == 3 {
            let [i, j] = window[1].pos;
            write!(out, "{i} {j}")?;
            for Witness {
                rise,
                delta,
                plane,
                x,
                y,
            } in review(grid, [&window[0], &window[1], &window[2]])
            {
                write!(out, " {rise} {delta} {plane} {x} {y}")?;
            }
            if grid.patch == 1 {
                let Witness {
                    rise,
                    delta,
                    plane,
                    x,
                    y,
                } = tile(grid, [&window[0], &window[1], &window[2]]);
                write!(out, " {rise} {delta} {plane} {x} {y}")?;
            }
            writeln!(out)?;
            window.pop_front();
        }
    }
    out.flush()
}

fn main() -> io::Result<()> {
    let grid = match std::env::args().nth(1).as_deref() {
        Some("native") => Grid {
            width: 128,
            height: 72,
            patch: 3,
        },
        Some("thumb") => Grid {
            width: 32,
            height: 32,
            patch: 1,
        },
        _ => {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "expected native or thumb",
            ))
        }
    };
    inspect(
        grid,
        io::stdin().lock(),
        io::BufWriter::new(io::stdout().lock()),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    fn grid() -> Grid {
        Grid {
            width: 7,
            height: 7,
            patch: 3,
        }
    }
    fn row(i: u32, j: u32, value: u8, swap: bool) -> Vec<u8> {
        let mut data = [i.to_le_bytes(), j.to_le_bytes()].concat();
        let mut planes = vec![128; 196];
        let offset = if swap { 49 } else { 147 };
        for y in 4..7 {
            planes[offset + y * 7 + 4..offset + y * 7 + 7].fill(value);
        }
        data.extend(planes);
        data
    }
    fn check(indices: &[(u32, u32)], v: u8, swap: bool) -> String {
        let mut buf = Vec::new();
        for &(i, j) in indices {
            buf.extend(row(i, j, if i == 1 { v } else { 128 }, swap));
        }
        let mut output = Vec::new();
        inspect(grid(), buf.as_slice(), &mut output).unwrap();
        String::from_utf8(output).unwrap()
    }
    #[test]
    fn thresholds_and_sign() {
        let positions = &[(0, 0), (1, 1), (2, 2)];
        for swap in [false, true] {
            for delta in [0i32, 7, 8, 23, 24, 127, -128] {
                let line = check(positions, (128 + delta) as u8, swap);
                let values = line
                    .split_whitespace()
                    .map(|s| s.parse::<i32>().unwrap())
                    .collect::<Vec<_>>();
                for (slot, threshold) in [8, 8, 24].into_iter().enumerate() {
                    let at = 2 + 5 * slot;
                    let expected = if delta.abs() >= threshold {
                        [
                            delta.abs() * 9,
                            delta * 9 * if swap { -1 } else { 1 },
                            1,
                            4,
                            4,
                        ]
                    } else {
                        [0; 5]
                    };
                    assert_eq!(&values[at..at + 5], expected.as_slice());
                }
            }
        }
    }
    #[test]
    fn gaps_do_not_bridge() {
        for path in [[(0, 0), (1, 1), (3, 2)], [(0, 0), (1, 2), (2, 3)]] {
            assert!(check(&path, 200, false).is_empty());
        }
        assert_eq!(
            check(&[(4, 4), (5, 5), (9, 6), (10, 7), (11, 8)], 200, false)
                .split_whitespace()
                .take(2)
                .collect::<Vec<_>>(),
            ["10", "7"]
        );
    }
    #[test]
    fn reject_bad_input() {
        let rec = row(0, 0, 128, false);
        for input in [
            rec[..1].to_vec(),
            rec[..rec.len() - 1].to_vec(),
            rec.repeat(2),
        ] {
            assert!(inspect(grid(), input.as_slice(), io::sink()).is_err());
        }
    }
    #[test]
    fn moving_neighbor_prevents_quiet_vote() {
        let side = grid();
        let make = |r: Vec<u8>| Pair {
            pos: [0, 0],
            sums: side.sums(&r[8..]),
        };
        let flat = make(row(0, 0, 128, false));
        let mark = make(row(1, 1, 140, false));
        let mut r = row(2, 2, 128, false);
        r[8 + 49 + 2 * 7 + 2] += 1;
        let moved = make(r);
        let votes = review(side, [&flat, &mark, &moved]);
        assert_eq!(votes[0].rise, 108);
        assert_eq!(votes[1].rise, 0);
    }
    #[test]
    fn tile_checks_all_four_samples_and_both_planes() {
        let grid = Grid {
            width: 5,
            height: 5,
            patch: 1,
        };
        let flat = Pair {
            pos: [0, 0],
            sums: vec![120; 100],
        };
        let mut marked = Pair {
            pos: [1, 1],
            sums: flat.sums.clone(),
        };
        for p in [0, 1, 5, 6] {
            marked.sums[75 + p] -= 4;
        }
        let check = |m: &Pair| tile(grid, [&flat, m, &flat]);
        assert_eq!(
            check(&marked),
            Witness {
                rise: 4,
                delta: -4,
                plane: 1,
                x: 0,
                y: 0
            }
        );
        marked.sums[81] = 118;
        assert_eq!(check(&marked).rise, 2);
        for (p, v) in [(81, 119), (81, 122), (50, 121), (18, 121), (43, 121)] {
            let old = marked.sums[p];
            marked.sums[p] = v;
            assert_eq!(check(&marked).rise, 0);
            marked.sums[p] = old;
        }
        marked.sums.rotate_left(50);
        assert_eq!(check(&marked).delta, 2);
        assert_eq!(tile(grid, [&flat, &marked, &marked]).rise, 0);
    }
}
