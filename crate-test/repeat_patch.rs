// SPDX-License-Identifier: LGPL-2.1-or-later
//! Compare two occurrences within A and within B. Never invent a correspondence.
use std::io::{self, Read};

const W: usize = 256;
const H: usize = 144;
const SIZE: usize = W * H;

// A0, A1, B0, B1 are the respective earlier and later luma planes.
// Return the strongest common rise and fall at the same 3 x 3 location.
fn agreement(raw: &[u8]) -> [i32; 2] {
    let mut col = [[0i32; W]; 2];
    let mut peaks = [0; 2];
    for y in 0..H {
        let mut sums = [0; 2];
        for x in 0..W {
            for k in 0..2 {
                let i = 2 * k * SIZE + y * W + x;
                let diff = |n: usize| i32::from(raw[n + SIZE]) - i32::from(raw[n]);
                col[k][x] += diff(i);
                if y >= 3 {
                    col[k][x] -= diff(i - 3 * W);
                }
                sums[k] += col[k][x];
                if x >= 3 {
                    sums[k] -= col[k][x - 3];
                }
            }
            if y >= 2 && x >= 2 {
                peaks[0] = peaks[0].max(sums[0].min(sums[1]));
                peaks[1] = peaks[1].max(-sums[0].max(sums[1]));
            }
        }
    }
    peaks
}

fn main() -> io::Result<()> {
    let mut raw = vec![0; 4 * SIZE];
    let mut input = io::stdin().lock();
    while input.read(&mut raw[..1])? != 0 {
        input.read_exact(&mut raw[1..])?;
        let [up, down] = agreement(&raw);
        println!("{up} {down}");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn put(raw: &mut [u8], plane: usize, pos: usize, v: u8) {
        for y in 0..3 {
            let base = plane * SIZE + pos + y * W;
            raw[base..base + 3].fill(v);
        }
    }
    #[test]
    fn signed_minimum_and_edges() {
        let mut data = vec![100; 4 * SIZE];
        for (k, v) in [(1, 149), (3, 132)] {
            put(&mut data, k, 0, v);
        }
        for (k, v) in [(1, 48), (3, 24)] {
            put(&mut data, k, SIZE - 2 * W - 3, v);
        }
        assert_eq!(agreement(&data), [9 * 32, 9 * 52]);
        data.rotate_left(2 * SIZE);
        assert_eq!(agreement(&data), [9 * 32, 9 * 52]);
    }
    #[test]
    fn different_locations_or_opposite_changes_do_not_count() {
        let mut data = vec![100; 4 * SIZE];
        put(&mut data, 1, 1000, 177);
        put(&mut data, 3, 1024, 188);
        assert_eq!(agreement(&data), [0, 0]);
        put(&mut data, 3, 1000, 25);
        assert_eq!(agreement(&data), [0, 0]);
    }
}
