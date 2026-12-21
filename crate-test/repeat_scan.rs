// SPDX-License-Identifier: LGPL-2.1-or-later
//! Bounded single-stream repeat evidence for proposed matches. No pair selection.
use std::collections::VecDeque;
use std::io::{self, Read};

const RUN: usize = 6;
const LIMIT: usize = 96;
const Y: usize = 256 * 144;
const FRAME: usize = Y * 3 / 2;
const CELLS: usize = Y / 16;

struct Picture {
    tiles: Vec<u8>,
    step: u32,
}

fn reduce(block: &[u8], width: usize, side: usize, out: &mut Vec<u8>) {
    let area = side * side;
    for strip in block.chunks_exact(width * side) {
        for x in (0..width).step_by(side) {
            let sum: usize = strip
                .chunks_exact(width)
                .flat_map(|row| row[x..x + side].iter())
                .map(|&v| v as usize)
                .sum();
            out.push(((sum + area / 2) / area) as u8);
        }
    }
}

fn peak(a: &[u8], b: &[u8]) -> u32 {
    a.iter()
        .zip(b)
        .map(|(&x, &y)| x.abs_diff(y))
        .max()
        .unwrap()
        .into()
}

impl Picture {
    fn new(raw: &[u8], prev: Option<&Picture>) -> Self {
        let mut tiles = Vec::with_capacity(3 * CELLS);
        reduce(&raw[..Y], 256, 4, &mut tiles);
        reduce(&raw[Y..], 128, 2, &mut tiles);
        let step = prev.map_or(0, |p| peak(&tiles[..CELLS], &p.tiles[..CELLS]));
        Self { tiles, step }
    }
}

#[derive(Clone, Copy, Default)]
struct Vote {
    error: u32,
    movement: u32,
    dot: i64,
    energy: i64,
}

fn changes(a: &Picture, prev_a: &Picture, b: &Picture, prev_b: &Picture) -> (i64, i64) {
    // Signed step agreement. A static difference between encodes cancels.
    let mut dot = 0;
    let mut energy = 0;
    for k in 0..CELLS {
        let x = i64::from(a.tiles[k]) - i64::from(prev_a.tiles[k]);
        let y = i64::from(b.tiles[k]) - i64::from(prev_b.tiles[k]);
        dot += x * y;
        energy += x * x + y * y;
    }
    (dot, energy)
}

#[derive(Default)]
struct Span {
    last: [Vote; RUN],
    count: usize,
}

impl Span {
    fn offer(&mut self, y: u32, chroma: u32, movement: u32, changes: (i64, i64)) -> u8 {
        if y > 64 || chroma > 32 {
            self.count = 0;
            return 0;
        }
        self.last.rotate_left(1);
        self.last[RUN - 1] = Vote {
            error: y,
            movement,
            dot: changes.0,
            energy: changes.1,
        };
        self.count = (self.count + 1).min(RUN);
        if self.count < RUN {
            return 0;
        }
        let steps = &self.last[1..];
        if steps.iter().filter(|s| s.movement >= 16).count() < 3 {
            return 0;
        }
        let motion: u32 = steps.iter().map(|s| s.movement.pow(2)).sum();
        let noise: u32 = self.last.iter().map(|s| s.error.pow(2)).sum();
        let original = self.last.iter().all(|v| v.error <= 36) && motion > 2 * noise;
        let dot: i64 = steps.iter().map(|s| s.dot).sum();
        let energy: i64 = steps.iter().map(|s| s.energy).sum();
        let coherent = energy > 0 && 8 * dot >= 3 * energy;
        u8::from(original) | (u8::from(coherent) << 1)
    }
}

// In the optional second pass a compact local change should not by itself
// prevent two otherwise similar spans from reaching the detail comparison.
fn luminance(a: &[u8], b: &[u8], detail: bool) -> u32 {
    let peak = peak(a, b);
    if detail
        && peak > 64
        && a.iter()
            .zip(b)
            .filter(|(u, v)| u.abs_diff(**v) > 64)
            .take(5)
            .count()
            <= 4
    {
        64
    } else {
        peak
    }
}

#[derive(Default)]
struct Scan {
    detail: bool,
    recent: VecDeque<Picture>,
    spans: Vec<Span>,
}

impl Scan {
    fn push(&mut self, frame: &[u8], mut found: impl FnMut(usize, u8)) {
        if self.spans.is_empty() {
            self.spans.resize_with(LIMIT + 1, Span::default);
        }
        let current = Picture::new(frame, self.recent.back());
        let n = self.recent.len();
        for lag in RUN..=n.min(LIMIT) {
            let old = &self.recent[n - lag];
            let y = luminance(&current.tiles[..CELLS], &old.tiles[..CELLS], self.detail);
            let uv = if y > 64 {
                0
            } else {
                peak(&current.tiles[CELLS..], &old.tiles[CELLS..])
            };
            let motion = if y <= 64 && uv <= 32 && n > lag {
                changes(
                    &current,
                    &self.recent[n - 1],
                    old,
                    &self.recent[n - lag - 1],
                )
            } else {
                (0, 0)
            };
            let flags = self.spans[lag].offer(y, uv, current.step.min(old.step), motion);
            if flags != 0 {
                found(lag, flags);
            }
        }
        if n > LIMIT {
            self.recent.pop_front();
        }
        self.recent.push_back(current);
    }
}

fn scan(
    detail: bool,
    mut input: impl Read,
    mut emit: impl FnMut(usize, usize, u8),
) -> io::Result<()> {
    let mut raw = vec![0; FRAME];
    let mut state = Scan {
        detail,
        ..Scan::default()
    };
    let mut end = 0;
    while input.read(&mut raw[..1])? != 0 {
        input.read_exact(&mut raw[1..])?;
        state.push(&raw, |lag, flags| emit(end, lag, flags));
        end += 1;
    }
    Ok(())
}

fn main() -> io::Result<()> {
    let detail = match std::env::args().skip(1).collect::<Vec<_>>().as_slice() {
        [] => false,
        [s] if s == "--detail-peers" => true,
        _ => {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "expected [--detail-peers]",
            ))
        }
    };
    scan(detail, io::stdin().lock(), |end, lag, flags| {
        println!("{end} {lag} {flags}")
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn rolled(gap: usize, delta: u8, chroma: u8) -> Vec<(usize, usize)> {
        let mut out = vec![];
        let mut state = Scan::default();
        for i in 0..gap + RUN {
            let mut pic = vec![128; FRAME];
            let t = i % gap;
            pic[..Y].fill(if t < RUN {
                40 + 130 * (t % 2) as u8
            } else {
                92
            });
            if i >= gap {
                pic[..Y].iter_mut().for_each(|x| *x += delta);
                pic[FRAME - 4..].fill(128 + chroma);
                pic[FRAME - 132..FRAME - 128].fill(128 + chroma);
            }
            state.push(&pic, |d, bits| {
                if bits & 1 != 0 {
                    out.push((i, d))
                }
            });
            assert!(state.recent.len() <= LIMIT + 1);
        }
        out
    }

    #[test]
    fn inclusive_boundaries() {
        for lag in [RUN, LIMIT] {
            assert_eq!(rolled(lag, 36, 32), vec![(lag + RUN - 1, lag)]);
            assert!(rolled(lag, 37, 0).is_empty());
            assert!(rolled(lag, 0, 33).is_empty());
        }
        assert!(rolled(LIMIT + 1, 0, 0).is_empty());
    }
    #[test]
    fn stills_and_one_flash_do_not_vote() {
        let mut s = Span::default();
        for t in 0..32 {
            assert_eq!(
                s.offer(0, 0, if (8..10).contains(&t) { 100 } else { 0 }, (1, 2)),
                0
            );
        }
    }
    #[test]
    fn a_bad_sample_breaks_the_run() {
        let mut s = Span::default();
        for y in [0, 0, 0, 0, 0, 37, 0, 0, 0, 0, 0] {
            assert_eq!(s.offer(y, 0, 80, (0, 0)), 0);
        }
        assert_eq!(s.offer(0, 0, 80, (0, 0)), 1);
        assert_eq!(s.offer(0, 0, 80, (0, 0)), 1);
    }
    #[test]
    fn truncated_input_is_an_error() {
        assert_eq!(
            scan(false, &[0; 13][..], |_, _, _| unreachable!())
                .unwrap_err()
                .kind(),
            io::ErrorKind::UnexpectedEof
        );
    }
    #[test]
    fn descriptor_has_three_planes() {
        let mut raw = vec![0; FRAME];
        raw[..Y].fill(27);
        raw[Y..Y + Y / 4].fill(62);
        raw[Y + Y / 4..].fill(219);
        let p = Picture::new(&raw, None);
        assert_eq!(p.tiles.len(), 3 * CELLS);
        for (block, val) in p.tiles.as_chunks::<CELLS>().0.iter().zip([27, 62, 219]) {
            assert!(block.iter().all(|&x| x == val));
        }
    }

    #[test]
    fn signed_threshold_and_caps() {
        for (error, chroma, dot, expected) in [
            (64, 32, 3, 2),
            (65, 32, 3, 0),
            (64, 33, 3, 0),
            (64, 32, 2, 0),
            (64, 32, -4, 0),
            (5, 1, 4, 3),
        ] {
            let mut span = Span::default();
            for _ in 1..RUN {
                assert_eq!(span.offer(error, chroma, 25, (dot, 8)), 0);
            }
            assert_eq!(span.offer(error, chroma, 25, (dot, 8)), expected);
        }
    }
    #[test]
    fn identical_motion_with_a_brightness_offset() {
        let raw = |v| Picture::new(&vec![v; FRAME], None);
        let (a, b, c, d) = (raw(48), raw(18), raw(96), raw(66));
        let (dot, energy) = changes(&a, &b, &c, &d);
        assert_eq!(2 * dot, energy);
        assert!(energy > 0);
        assert_eq!(changes(&a, &b, &d, &c), (-dot, energy));
    }

    #[test]
    fn allowance_applies_only_to_detail_nominations() {
        let a = [0; 6];
        assert_eq!(luminance(&a, &[8, 66, 72, 88, 64, 99], false), 99);
        assert_eq!(luminance(&a, &[8, 66, 72, 88, 64, 99], true), 64);
        assert_eq!(luminance(&a, &[8, 66, 72, 88, 65, 99], true), 99);
    }
}
