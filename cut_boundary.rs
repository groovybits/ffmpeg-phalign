//! Locate one possible deletion between two observed matches. Diagnostic only.
//! Input is a stream of paired, inclusive windows from an existing matcher.
//! Each record starts with two byte counts in frames, then all A and all B
//! thumbnails. Each thumbnail is planar Y, Cb, Cr at 32x32 per plane.
use std::io::{self, Read};
const Y: usize = 1024;
const SIZE: usize = Y * 3;
const LIMIT: usize = 33;
type Image = [u8; SIZE];

pub(crate) fn picture(a: &Image, b: &Image) -> [i32; 2] {
    let mut cost = [0, 0];
    for i in 0..SIZE {
        cost[usize::from(i >= Y)] += a[i].abs_diff(b[i]).min(12) as i32;
    }
    cost
}

pub(crate) fn motion(a: &Image, b: &Image, c: &Image, d: &Image) -> i32 {
    (0..Y)
        .map(|i| {
            let change = (b[i] as i32 - a[i] as i32) - (d[i] as i32 - c[i] as i32);
            change.abs().min(12)
        })
        .sum()
}

// Accept a boundary only when both neighbors beat every picture in the
// proposed hole. Ignore samples that barely differ between the alternatives.
pub(crate) fn evidence(neighbor: &Image, skipped: &Image, target: &Image) -> bool {
    let (mut count, mut span, mut margin) = (0, 0, 0);
    for i in 0..SIZE {
        let delta = neighbor[i].abs_diff(skipped[i]) as i32;
        if delta >= 3 {
            count += 1;
            span += delta;
            margin +=
                skipped[i].abs_diff(target[i]) as i32 - neighbor[i].abs_diff(target[i]) as i32;
        }
    }
    count >= 8 && 4 * margin >= span
}

// A net length difference can hide a larger deletion and a hold. Check
// whether two consecutive pictures support the same competing alignment.
fn conflict(a: &[Image], b: &[Image], cut: usize) -> bool {
    let gap = a.len() - b.len();
    for shift in [-3isize, -2, -1, 1, 2, 3] {
        let mut previous = false;
        for (j, target) in b.iter().enumerate().take(b.len() - 1).skip(1) {
            let predicted = if j < cut { j } else { j + gap };
            let better = predicted
                .checked_add_signed(shift)
                .and_then(|i| a.get(i))
                .is_some_and(|other| evidence(other, &a[predicted], target));
            if previous && better {
                return true;
            }
            previous = better;
        }
    }
    false
}

fn infer(a: &[Image], b: &[Image]) -> Option<(usize, bool)> {
    // Either direction is canonicalized to longer side A by the caller.
    if b.len() < 3 || a.len() <= b.len() || a.len() > LIMIT {
        return None;
    }
    let gap = a.len() - b.len();
    let last = b.len() - 1;
    // Advance the cut one picture at a time. Only the newly reassigned
    // picture and the two motion transitions beside it can change.
    let mut scores = [0i32; 3];
    let mut best = [0i32; 3];
    let mut winner = [Some(0); 3];
    for k in 1..last {
        let right = k + gap;
        let left_cost = picture(&a[k], &b[k]);
        let right_cost = picture(&a[right], &b[k]);
        for i in 0..2 {
            scores[i] += left_cost[i] - right_cost[i];
        }
        let edge = |p, q, j| motion(&a[p], &a[q], &b[j], &b[j + 1]);
        scores[2] += edge(k - 1, k, k - 1) + edge(k, right + 1, k)
            - edge(k - 1, right, k - 1)
            - edge(right, right + 1, k);
        for i in 0..3 {
            if scores[i] < best[i] {
                best[i] = scores[i];
                winner[i] = Some(k);
            } else if scores[i] == best[i] {
                winner[i] = None;
            }
        }
    }
    let k = winner[0]?;
    if winner != [Some(k); 3] {
        return None;
    }
    let strong = a[k + 1..=k + gap]
        .iter()
        .all(|skip| evidence(&a[k], skip, &b[k]) && evidence(&a[k + gap + 1], skip, &b[k + 1]));
    Some((k + 1, strong))
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut size = [0; 2];
    while input.read(&mut size[..1])? == 1 {
        input.read_exact(&mut size[1..])?;
        let [m, n] = size.map(usize::from);
        if m.min(n) < 2 || m.max(n) > LIMIT || m == n {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let mut frames = vec![[0; SIZE]; m + n];
        for pixels in &mut frames {
            input.read_exact(pixels)?;
        }
        let (a, b) = frames.split_at(m);
        let (a, b, side) = if m > n { (a, b, 0) } else { (b, a, 1) };
        match infer(a, b) {
            Some((i, ok)) => {
                let stage = if !ok {
                    0
                } else if conflict(a, b, i) {
                    1
                } else {
                    2
                };
                println!("{side} {i} {stage}");
            }
            None => println!("{side} -1 0"),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn single_and_multiple_gaps() {
        let a: Vec<Image> = (0..20).map(|i| [i * 9; SIZE]).collect();
        for gap in [1, 2, 5] {
            for first in 1..a.len() - gap {
                let mut b = a.clone();
                b.drain(first..first + gap);
                assert_eq!(infer(&a, &b), Some((first, true)));
            }
        }
    }

    #[test]
    fn quiet_gap_is_uncertain() {
        let a: Vec<Image> = (0..10).map(|i| [i; SIZE]).collect();
        let mut b = a.clone();
        b.remove(4);
        assert_eq!(infer(&a, &b), Some((4, false)));
        assert_eq!(infer(&a[..3], &b[..2]), None);
        assert_eq!(infer(&[[8; SIZE]; 6], &[[8; SIZE]; 5]), None);
    }

    #[test]
    fn larger_hole_then_hold() {
        let a: Vec<Image> = (0..15).map(|i| [i * 10; SIZE]).collect();
        let b: Vec<Image> = [0, 1, 2, 3, 4, 8, 9, 9, 9, 10, 11, 12, 13, 14]
            .iter()
            .map(|i| a[*i])
            .collect();
        assert!(conflict(&a, &b, 5));
        let mut simple = a.clone();
        simple.remove(5);
        assert!(!conflict(&a, &simple, 5));
    }

    #[test]
    fn minimum_spatial_support() {
        let quiet = [42; SIZE];
        let mut changed = quiet;
        changed[..7].fill(45);
        assert!(!evidence(&quiet, &changed, &quiet));
        changed[7] = 45;
        assert!(evidence(&quiet, &changed, &quiet));
        assert!(!evidence(&quiet, &changed, &changed));
    }
}
