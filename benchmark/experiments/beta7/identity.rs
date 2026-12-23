// SPDX-License-Identifier: LGPL-2.1-or-later
//! Read only the luma of accepted pairs. Two earlier and two later pairs
//! support each center. The caller checks clocks and distances separately.
use std::collections::VecDeque;
use std::io::{self, Read, Write};

const W: usize = 256;
const H: usize = 144;
const AREA: usize = W * H;
const NX: usize = W / 4;
const NY: usize = H / 4;
const SAMPLES: i32 = 12 * 8;

#[derive(Default, Copy, Clone)]
struct Block {
    signed: i32,
    up: i32,
    down: i32,
    texture: i32,
}

fn measure(a: &[u8], b: &[u8]) -> Vec<Block> {
    let mut tiles = vec![Block::default(); NX * NY];
    for (k, t) in tiles.iter_mut().enumerate() {
        let base = k / NX * 4 * W + k % NX * 4;
        for y in 0..4 {
            for x in 0..4 {
                let p = base + y * W + x;
                let delta = a[p] as i32 - b[p] as i32;
                t.signed += delta;
                t.up += i32::from(delta >= 2);
                t.down += i32::from(delta <= -2);
                for v in [a, b] {
                    if x > 0 {
                        t.texture += v[p].abs_diff(v[p - 1]) as i32;
                    }
                    if y > 0 {
                        t.texture += v[p].abs_diff(v[p - W]) as i32;
                    }
                }
            }
        }
    }
    // A 12x8 footprint contains six 4x4 blocks and 288 within-block
    // horizontal and vertical differences over both images.
    let mut patches = Vec::with_capacity((NX - 2) * (NY - 1));
    for y in 0..NY - 1 {
        for x in 0..NX - 2 {
            let mut p = Block::default();
            for d in [0, 1, 2, NX, NX + 1, NX + 2] {
                let t = tiles[y * NX + x + d];
                p.signed += t.signed;
                p.up += t.up;
                p.down += t.down;
                p.texture += t.texture;
            }
            patches.push(p);
        }
    }
    patches
}

// Previous and following evidence are oriented toward the center's sign.
// A persistent difference on either side lowers the score. No veto here.
fn evidence([a, b, c, d, e]: [Block; 5]) -> [i32; 6] {
    let sign = c.signed.signum();
    let left = (sign * a.signed).max(sign * b.signed).max(0);
    let right = (sign * d.signed).max(sign * e.signed).max(0);
    let coherent = if sign > 0 {
        c.up
    } else if sign < 0 {
        c.down
    } else {
        0
    };
    let bias = c.signed.abs();
    let rise = bias - left.max(right);
    // Above 3*96 requires mean error >3 and an increase >2 levels.
    let score = if coherent * 4 >= 3 * SAMPLES {
        bias.min(rise + SAMPLES).max(0)
    } else {
        0
    };
    [c.signed, left, right, coherent, c.texture, score]
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut out = io::BufWriter::new(io::stdout().lock());
    let mut n = [0; 4];
    input.read_exact(&mut n)?;
    let count = u32::from_le_bytes(n);
    assert!(count <= 300);
    let mut q = VecDeque::with_capacity(5);
    let mut pair = vec![0; 2 * AREA];
    for _ in 0..count {
        input.read_exact(&mut pair)?;
        q.push_back(measure(&pair[..AREA], &pair[AREA..]));
        if q.len() == 5 {
            for k in 0..q[2].len() {
                for value in evidence(std::array::from_fn(|i| q[i][k])) {
                    out.write_all(&value.to_le_bytes())?;
                }
            }
            q.pop_front();
        }
    }
    assert_eq!(input.read(&mut n)?, 0);
    out.flush()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn last_patch_and_persistence() {
        let blank = vec![0; AREA];
        let mut stamp = blank.clone();
        for y in H - 8..H {
            stamp[(y + 1) * W - 12..(y + 1) * W].fill(6);
        }
        let z = Block::default();
        let patch = |a, b| *measure(a, b).last().unwrap();
        let p = patch(&stamp, &blank);
        let n = patch(&blank, &stamp);
        assert_eq!(evidence([z, z, p, z, z]), [576, 0, 0, 96, 0, 576]);
        assert_eq!(evidence([z, z, n, z, z]), [-576, 0, 0, 96, 0, 576]);
        assert_eq!(evidence([z, p, p, n, z]), [576, 576, 0, 96, 0, 96]);
        assert_eq!(evidence([z, z, n, z, n]), [-576, 0, 576, 96, 0, 96]);
    }

    #[test]
    fn texture_extremes_and_cancellation() {
        let a: Vec<u8> = (0..AREA)
            .map(|i| if (i / W + i % W) % 2 == 1 { 255 } else { 0 })
            .collect();
        let b: Vec<u8> = a.iter().map(|p| 255 - p).collect();
        let z = Block::default();
        let v = measure(&a, &b);
        assert_eq!(v.len(), 2170);
        assert!(v
            .iter()
            .all(|&p| evidence([z, z, p, z, z]) == [0, 0, 0, 0, 288 * 255, 0]));
    }
}
