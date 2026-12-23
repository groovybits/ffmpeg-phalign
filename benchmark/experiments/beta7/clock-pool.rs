// SPDX-License-Identifier: LGPL-2.1-or-later
//! Offline timing hypotheses only. No pixels, labels, or recipe names enter.
//! A gap seen only on every second index can hide a field-order reversal.
use std::io::{self, BufRead};

type Index = (usize, usize);
const LIMIT: usize = 2048;
const NEAR: usize = 16;

fn regular(a: &[i64], b: &[i64]) -> bool {
    let n = (a.len() - 1) as i128;
    let elapsed = |ts: &[i64], k: usize| i128::from(ts[k]) - i128::from(ts[0]);
    for seq in [a, b] {
        let span = elapsed(seq, seq.len() - 1);
        if seq.windows(2).any(|t| t[1] <= t[0])
            || (1..seq.len()).any(|k| (elapsed(seq, k) * n - span * k as i128).abs() > 1000 * n)
        {
            return false;
        }
    }
    (1..a.len()).all(|k| (elapsed(a, k) - elapsed(b, k)).abs() <= 1000)
}

fn both_phases(points: &[Index], k: usize) -> bool {
    let (i, j) = points[k];
    let end = points[k + 1].0;
    if (end - i) % 2 == 1 {
        return true;
    }
    let agrees = |(x, y): &Index| *x + j == *y + i;
    for &(x, y) in points[..k].iter().rev() {
        if i - x > NEAR || !agrees(&(x, y)) {
            break;
        }
        if (i - x) % 2 == 1 {
            return true;
        }
    }
    for &(x, y) in &points[k + 2..] {
        if x - end > NEAR || !agrees(&(x, y)) {
            break;
        }
        if (x - i) % 2 == 1 {
            return true;
        }
    }
    false
}

pub fn proposals(a: &[i64], b: &[i64], points: &[Index]) -> Option<Vec<Index>> {
    if a.len() > LIMIT
        || b.len() > LIMIT
        || points.len() > a.len().min(b.len())
        || points.iter().any(|&(i, j)| i >= a.len() || j >= b.len())
        || points
            .windows(2)
            .any(|p| p[0].0 >= p[1].0 || p[0].1 >= p[1].1)
    {
        return None;
    }
    let mut out = Vec::new();
    for (k, p) in points.windows(2).enumerate() {
        let ((i, j), (x, y)) = (p[0], p[1]);
        if (2..=5).contains(&(x - i))
            && x - i == y - j
            && regular(&a[i..=x], &b[j..=y])
            && both_phases(points, k)
        {
            out.extend((1..x - i).map(|step| (i + step, j + step)));
        }
    }
    Some(out)
}

// One line per bounded test input. Timestamps are microseconds, followed by
// anchor pairs in input order. Run both directions before returning positions.
fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let mut fields = line.split_whitespace();
        let mut next = || fields.next().unwrap().parse::<i64>().unwrap();
        let (na, nb, count) = (next() as usize, next() as usize, next() as usize);
        assert!(na <= LIMIT && nb <= LIMIT && count <= na.min(nb));
        let a: Vec<_> = (0..na).map(|_| next()).collect();
        let b: Vec<_> = (0..nb).map(|_| next()).collect();
        let points: Vec<_> = (0..count)
            .map(|_| (next() as usize, next() as usize))
            .collect();
        assert!(fields.next().is_none());
        let swap = |pairs: &[Index]| pairs.iter().map(|&(i, j)| (j, i)).collect::<Vec<_>>();
        let result = proposals(&a, &b, &points).unwrap();
        assert_eq!(swap(&result), proposals(&b, &a, &swap(&points)).unwrap());
        let rows: Vec<_> = result.into_iter().map(|(i, j)| [i, j]).collect();
        println!("{rows:?}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const TIMES: [i64; 8] = [0, 33000, 67000, 100000, 133000, 167000, 200000, 234000];
    #[test]
    fn alternating_anchors_are_not_enough() {
        assert_eq!(
            proposals(&TIMES, &TIMES, &[(1, 0), (3, 2), (5, 4), (7, 6)]),
            Some(vec![])
        );
        assert_eq!(
            proposals(&TIMES, &TIMES, &[(0, 1), (2, 3), (4, 5), (6, 7)]),
            Some(vec![])
        );
    }
    #[test]
    fn accept_quantized_clock_and_absolute_start() {
        let b = TIMES.map(|t| t + 8000000);
        assert_eq!(
            proposals(&TIMES, &b, &[(0, 0), (2, 2), (3, 3)]),
            Some(vec![(1, 1)])
        );
        assert_eq!(
            proposals(&TIMES, &b, &[(0, 0), (3, 3)]),
            Some(vec![(1, 1), (2, 2)])
        );
    }
    #[test]
    fn no_witness_across_offset_change() {
        assert_eq!(
            proposals(&TIMES, &TIMES, &[(0, 0), (2, 1), (5, 5), (7, 7)]),
            Some(vec![])
        );
    }
    #[test]
    fn never_recruit_earlier_guesses() {
        let ts: Vec<_> = (0..23).map(|i| i * 40000).collect();
        let pairs: Vec<_> = std::iter::once((1, 1))
            .chain((2..=22).step_by(2).map(|i| (i, i)))
            .collect();
        let out = proposals(&ts, &ts, &pairs).unwrap();
        assert!(out.contains(&(17, 17)) && !out.contains(&(19, 19)) && !out.contains(&(21, 21)));
    }
    #[test]
    fn reject_clock_jump_repeat_and_unbalanced_gap() {
        let p = [(0, 0), (3, 3)];
        for t in [0, 66000, 35000, i64::MAX, i64::MIN] {
            let mut b = TIMES;
            b[1] = t;
            assert_eq!(proposals(&TIMES, &b, &p), Some(vec![]));
        }
        assert_eq!(proposals(&TIMES, &TIMES, &[(0, 0), (3, 2)]), Some(vec![]));
        assert_eq!(proposals(&TIMES, &TIMES, &[(0, 0), (7, 7)]), Some(vec![]));
    }
    #[test]
    fn malformed_rows_fail_closed() {
        assert!(proposals(&TIMES, &TIMES, &[(4, 3), (3, 4)]).is_none());
        assert!(proposals(&TIMES, &TIMES, &[(0, 0), (8, 1)]).is_none());
        assert!(proposals(&TIMES, &TIMES, &[(0, 0), (2, 0)]).is_none());
        assert!(proposals(&[0; LIMIT + 1], &TIMES, &[]).is_none());
    }
}
