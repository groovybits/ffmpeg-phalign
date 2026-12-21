// SPDX-License-Identifier: LGPL-2.1-or-later
//! Single-stream repeat diagnostic. One record holds a padded 32x32 picture
//! and a 96x96 thumbnail, both Gray8. One invocation per continuous segment.
use mean64::Mean64;
use std::collections::VecDeque;
use std::io::{self, Read, Write};

const RUN: usize = 4;
const LIMIT: usize = 96;
type Descriptor = [Option<u64>; 10];

fn describe(h: &Mean64, bytes: &[u8]) -> Descriptor {
    std::array::from_fn(|k| {
        let start = if k == 0 {
            0
        } else {
            96 * 32 * (1 + (k - 1) / 3) + (k - 1) % 3 * 32
        };
        let mut patch = [0; 1024];
        for (i, row) in patch.chunks_exact_mut(32).enumerate() {
            let j = start + i * 96;
            row.copy_from_slice(&bytes[j..j + 32]);
        }
        h.hash(&patch)
    })
}

// A rising bit cannot corroborate a falling bit. Every step needs support.
// Compare whole and regional evidence separately with the same rule.
fn agrees(history: &VecDeque<Descriptor>, lag: usize, grid: bool) -> bool {
    let start = history.len() - RUN;
    let range = if grid { 1..10 } else { 0..1 };
    let mut common = 0;
    let mut flips = 0;
    for n in start..history.len() {
        let mut distance = 0;
        let mut valid = 0;
        let mut step = 0;
        for k in range.clone() {
            let (Some(a), Some(b)) = (history[n - lag][k], history[n][k]) else {
                continue;
            };
            valid += 1;
            distance += (a ^ b).count_ones();
            if n > start {
                if let (Some(p), Some(q)) = (history[n - lag - 1][k], history[n - 1][k]) {
                    let left = p ^ a;
                    let right = q ^ b;
                    step += (left & right & !(p ^ q)).count_ones();
                    flips += left.count_ones() + right.count_ones();
                }
            }
        }
        if valid == 0 || distance > 6 * valid || (n > start && step == 0) {
            return false;
        }
        common += step;
    }
    4 * common >= flips
}

fn scan(mut input: impl Read, mut out: impl Write) -> io::Result<()> {
    let mut bytes = [0; 96 * 128];
    let h = Mean64::new();
    let mut history = VecDeque::with_capacity(LIMIT + RUN);
    let mut n = 0u64;
    while input.read(&mut bytes[..1])? != 0 {
        input.read_exact(&mut bytes[1..])?;
        if history.len() == LIMIT + RUN {
            history.pop_front();
        }
        history.push_back(describe(&h, &bytes));
        for lag in RUN..=history.len().saturating_sub(RUN) {
            let mask = u8::from(agrees(&history, lag, false))
                | (u8::from(agrees(&history, lag, true)) << 1);
            if mask != 0 {
                writeln!(out, "{n} {lag} {mask}")?;
            }
        }
        n += 1;
    }
    out.flush()
}
fn main() -> io::Result<()> {
    scan(io::stdin().lock(), io::stdout().lock())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn series(a: [u64; 4], b: [u64; 4], region: usize) -> VecDeque<Descriptor> {
        a.into_iter()
            .chain(b)
            .map(|bits| {
                let mut item = [None; 10];
                item[region] = Some(bits);
                item
            })
            .collect()
    }
    #[test]
    fn distinguishes_direction_and_regions() {
        let a = [0, 1, 3, 7];
        let b = series(a, a, 9);
        assert!(agrees(&b, 4, true));
        assert!(!agrees(&b, 4, false));
        assert!(!agrees(&series(a, [7, 6, 4, 0], 0), 4, false));
        assert!(!agrees(&series([1; 4], [1; 4], 1), 4, true));
        assert!(!agrees(&series(a, [0, 1, 3, 3], 8), 4, true));
        assert!(!agrees(&series(a, a.map(|x| x | 0xff00), 0), 4, false));
    }
    #[test]
    fn exact_limit_and_no_longer() {
        let mut input = vec![0; 96 * 128 * 104];
        for n in [0, 1, 2, 3, 96, 97, 98, 99] {
            for y in 0..32 {
                for x in 0..32 {
                    input[n * 96 * 128 + y * 96 + x] = if x < 5 + 6 * (n % 4) { 210 } else { 32 };
                }
            }
        }
        let mut buf = Vec::new();
        scan(&input[..], &mut buf).unwrap();
        assert_eq!(String::from_utf8(buf).unwrap(), "99 96 1\n");
        input.push(0);
        assert_eq!(
            scan(&input[..], io::sink()).unwrap_err().kind(),
            io::ErrorKind::UnexpectedEof
        );
    }
}
