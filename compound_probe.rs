//! A bounded timing diagnostic. Neither anchors nor inferred steps enter the pair map.
//! The longer side is treated as the source. Each hypothesis places one
//! deletion and zero to four extra copies of one surviving source picture.
#[allow(dead_code)]
#[path = "cut_boundary.rs"]
mod single;

use single::{evidence, motion, picture};
use std::io::{self, Read};
const SIZE: usize = 3072;
const MAX: usize = 33;
const COPIES: usize = 4;
type Image = [u8; SIZE];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Edit {
    // Output transition into the first picture after the deletion.
    jump: usize,
    // Output position of the first picture played more than once.
    start: usize,
    copies: usize,
}

impl Edit {
    fn index(self, j: usize, net: usize) -> usize {
        let skip = if j >= self.jump { net + self.copies } else { 0 };
        j + skip - j.saturating_sub(self.start).min(self.copies)
    }

    fn describe(self, net: usize) -> [usize; 5] {
        let length = net + self.copies;
        [
            self.index(self.jump, net) - length,
            length,
            self.index(self.start, net),
            self.start,
            self.copies,
        ]
    }

    // Both sides of a gap must beat every omitted picture. Each play of the
    // held picture must beat either neighboring source picture on changed cells.
    fn supported(self, a: &[Image], b: &[Image]) -> bool {
        let [first, length, held, start, copies] = self.describe(a.len() - b.len());
        if held == 0 || held + 1 == a.len() {
            return false;
        }
        let before = &a[first - 1];
        let after = &a[first + length];
        a[first..first + length].iter().all(|skip| {
            evidence(before, skip, &b[self.jump - 1]) && evidence(after, skip, &b[self.jump])
        }) && b[start..=start + copies].iter().all(|frame| {
            evidence(&a[held], &a[held - 1], frame) && evidence(&a[held], &a[held + 1], frame)
        })
    }
}

#[derive(Clone, Copy)]
struct Best {
    value: i32,
    path: Option<Edit>,
}

impl Best {
    fn add(&mut self, score: i32, edit: Edit) {
        if score < self.value {
            self.value = score;
            self.path = Some(edit);
        } else if score == self.value {
            self.path = None;
        }
    }
}

fn solve(a: &[Image], b: &[Image]) -> Option<(Edit, bool)> {
    if a.len() <= b.len() || a.len() > MAX || b.len() < 4 {
        return None;
    }
    let net = a.len() - b.len();
    let mut best = [Best {
        value: i32::MAX,
        path: None,
    }; 3];
    // Cache only reachable cells and edges. Slots 0 and 1 are hold and
    // normal advance, 2..=6 are forward jumps of net + copies + 1.
    let mut costs = vec![None; a.len() * b.len()];
    let mut edges = vec![[None; COPIES + 3]; costs.len()];
    for copies in 0..=COPIES.min(b.len() - 2) {
        // A plain deletion is a competitor with one canonical representation.
        let last = if copies == 0 { 0 } else { b.len() - 1 - copies };
        for start in 0..=last {
            for jump in 1..b.len() {
                if jump > start && jump <= start + copies {
                    continue;
                }
                let edit = Edit {
                    jump,
                    start,
                    copies,
                };
                let mut sums = [0; 3];
                let mut prev = 0;
                for j in 1..b.len() {
                    let i = edit.index(j, net);
                    let k = j * a.len() + i;
                    let [y, uv] = *costs[k].get_or_insert_with(|| picture(&a[i], &b[j]));
                    let slot = if j == jump { 2 + copies } else { i - prev };
                    let m = *edges[k][slot]
                        .get_or_insert_with(|| motion(&a[prev], &a[i], &b[j - 1], &b[j]));
                    sums[0] += y;
                    sums[1] += uv;
                    sums[2] += m;
                    prev = i;
                }
                debug_assert_eq!(prev, a.len() - 1);
                for (metric, value) in best.iter_mut().zip(sums) {
                    metric.add(value, edit);
                }
            }
        }
    }
    let winner = best[0].path?;
    if winner.copies == 0 || best.iter().any(|m| m.path != Some(winner)) {
        return None;
    }
    Some((winner, winner.supported(a, b)))
}

// Check a previously reported simple deletion for a pause. One very
// similar step beside the shorter-side cut, or a whole run of such steps
// on the longer side, can make the apparent duration misleading.
// A quiet step only counts beside measurable motion in that input.
fn possible_hold(a: &[Image], b: &[Image], cut: usize) -> bool {
    let steps = |seq: &[Image]| {
        seq.windows(2)
            .map(|p| picture(&p[0], &p[1]).iter().sum::<i32>())
            .collect::<Vec<_>>()
    };
    let (x, y) = (steps(a), steps(b));
    let low = SIZE as i32 / 4;
    let gap = a.len() - b.len();
    let j = cut - 1;
    let short = y[j] >= SIZE as i32
        && ((j > 0 && y[j - 1] <= low) || y.get(j + 1).is_some_and(|&d| d <= low));
    let long = x.iter().any(|&d| d >= SIZE as i32)
        && x[j..=j + gap].iter().filter(|&&d| d <= low).count() >= gap;
    short || long
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut sizes = [0; 3];
    while input.read(&mut sizes[..1])? != 0 {
        input.read_exact(&mut sizes[1..])?;
        let [m, n, prior] = sizes.map(usize::from);
        if m.min(n) < 2 || m.max(n) > MAX || m == n || prior >= m.min(n) {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let mut frames = vec![[0; SIZE]; m + n];
        for f in &mut frames {
            input.read_exact(f)?;
        }
        let (a, b) = frames.split_at(m);
        let (src, dst, side) = if m >= n { (a, b, 0) } else { (b, a, 1) };
        if prior != 0 && !possible_hold(src, dst, prior) {
            println!("keep");
            continue;
        }
        match solve(src, dst) {
            Some((edit, strong)) => {
                let [i, d, k, j, c] = edit.describe(src.len() - dst.len());
                println!("{side} {i} {d} {k} {j} {c} {}", u8::from(strong));
            }
            None => println!("-"),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn strip(n: usize) -> Vec<Image> {
        (0..n).map(|i| [(i * 12) as u8; SIZE]).collect()
    }
    #[test]
    fn both_orders_and_competing_single_cut() {
        let src = strip(12);
        for (ids, expected) in [
            ([0, 1, 2, 6, 7, 7, 7, 8, 9, 10, 11], [3, 3, 7, 4, 2]),
            ([0, 1, 2, 2, 2, 3, 4, 8, 9, 10, 11], [5, 3, 2, 2, 2]),
        ] {
            let (edit, ok) = solve(&src, &ids.map(|i| src[i])).unwrap();
            assert!(ok);
            assert_eq!(edit.describe(1), expected);
        }
        for i in 1..11 {
            let mut other = src.clone();
            other.remove(i);
            assert!(solve(&src, &other).is_none());
        }
    }
    #[test]
    fn equal_cost_and_missing_evidence() {
        let flat = vec![[97; SIZE]; 12];
        assert!(solve(&flat, &flat[..11]).is_none());
        let mut src = strip(12);
        for f in &mut src {
            f[1024..].fill(128);
        }
        assert!(solve(&src, &[0, 1, 2, 6, 7, 7, 7, 8, 9, 10, 11].map(|i| src[i])).is_none());
    }
    #[test]
    fn pause_beside_cut_or_among_skipped_pictures() {
        let src = strip(9);
        let b = [0, 1, 2, 5, 5, 6, 7, 8].map(|i| src[i]);
        assert!(possible_hold(&src, &b, 3));
        assert!(!possible_hold(
            &src,
            &[0, 1, 2, 4, 5, 6, 7, 8].map(|i| src[i]),
            3
        ));
        let longer = [0, 1, 2, 2, 2, 3, 4, 5, 6, 7, 8].map(|i| src[i]);
        assert!(possible_hold(&longer, &src, 3));
        assert!(!possible_hold(&src, &src[..5], 1));
        assert!(!possible_hold(&src, &src[..5], 4));
    }
    #[test]
    fn all_enumerated_paths_have_fixed_endpoints() {
        for n in 4..MAX {
            for net in 1..=MAX - n {
                for copies in 0..=COPIES.min(n - 2) {
                    for start in 0..n - copies {
                        for jump in 1..n {
                            if jump > start && jump <= start + copies {
                                continue;
                            }
                            let edit = Edit {
                                jump,
                                start,
                                copies,
                            };
                            assert_eq!(edit.index(0, net), 0);
                            assert_eq!(edit.index(n - 1, net), n + net - 1);
                            for j in 1..n {
                                let step = edit.index(j, net) - edit.index(j - 1, net);
                                assert!(step <= 1 || (j == jump && step == 1 + net + copies));
                            }
                        }
                    }
                }
            }
        }
    }
}
