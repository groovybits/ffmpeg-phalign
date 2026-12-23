// SPDX-License-Identifier: LGPL-2.1-or-later
// Shift a three-picture window by one when the far neighbor ceased winning.
// No new proposal can be another proposal's anchor.
fn candidates(
    winners: &[bool],
    edges: &[bool],
    done: &[bool],
    left: &[bool],
    right: &[bool],
) -> Vec<usize> {
    let n = winners.len();
    if n < 3 || edges.len() != n - 1 || [done, left, right].iter().any(|v| v.len() != n) {
        return vec![];
    }
    let open = |i: usize| winners[i] && !done[i] && !left[i] && !right[i];
    let triple = |j: usize| edges[j] && edges[j + 1] && winners[j..j + 3].iter().all(|&x| x);
    let original = |i: usize| open(i) && triple(i.saturating_sub(1).min(n - 3));
    let supported = |i: usize| done[i] || original(i);
    (0..n)
        .filter(|&i| {
            if original(i) {
                return true;
            }
            if !open(i) || i == 0 || i + 1 == n {
                return false;
            }
            (i >= 2 && !winners[i + 1] && supported(i - 2) && supported(i - 1) && triple(i - 2))
                || (i + 2 < n
                    && !winners[i - 1]
                    && supported(i + 1)
                    && supported(i + 2)
                    && triple(i))
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn two_anchors_and_three_wins_required() {
        let no = [false; 6];
        let edges = [true; 5];
        let won = [false, true, true, true, false, false];
        assert_eq!(candidates(&won, &edges, &no, &no, &no), [2]);
        let mut pins = no;
        pins[1] = true;
        assert_eq!(candidates(&won, &edges, &pins, &no, &no), [2, 3]);
        pins[1] = false;
        pins[3] = true;
        assert_eq!(candidates(&won, &edges, &pins, &no, &no), [1, 2]);
        assert_eq!(candidates(&won, &edges, &pins, &no, &pins), [1, 2]);
        let mut masked = no;
        masked[1] = true;
        assert_eq!(candidates(&won, &edges, &pins, &no, &masked), [2]);
        assert_eq!(candidates(&won, &edges, &pins, &masked, &no), [2]);
    }

    #[test]
    fn exhaustive_short_maps_keep_original_and_reject_unmatched_centers() {
        let mask = |x: usize| (0..6).map(|k| x >> k & 1 == 1).collect::<Vec<_>>();
        for x in 0..64 {
            for y in 0..32 {
                for z in 0..64 {
                    let (w, e, d) = (mask(x), mask(y), mask(z));
                    let clear = [false; 6];
                    let result = candidates(&w, &e[..5], &d, &clear, &clear);
                    for i in 0usize..6 {
                        let lo = i.saturating_sub(1).min(3);
                        let original =
                            !d[i] && e[lo] && e[lo + 1] && w[lo..lo + 3].iter().all(|&v| v);
                        assert!(!original || result.contains(&i));
                        assert!(!result.contains(&i) || (w[i] && !d[i]));
                        if i == 0 || i == 5 {
                            assert_eq!(original, result.contains(&i));
                        }
                    }
                }
            }
        }
    }
}
