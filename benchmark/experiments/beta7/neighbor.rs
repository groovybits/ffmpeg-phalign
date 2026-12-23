// SPDX-License-Identifier: LGPL-2.1-or-later
// Diagnostic in the temporal module. The nominated center is always compared
// in full. One isolated error on the *neighbor* can obscure a transition.
fn localized(center: [&Grid; 2], other: [&Grid; 2]) -> bool {
    let difference = |pair: [&Grid; 2], k: usize| pair[0][k].abs_diff(pair[1][k]);
    let peak = (0..CELLS).max_by_key(|&k| difference(other, k)).unwrap();
    let value = difference(other, peak);
    let central = (0..CELLS).map(|k| difference(center, k)).max().unwrap();
    // Four units per code value. Reject diffuse changes, mild differences,
    // and cases where the center itself has a comparable local discrepancy.
    if value < 24 || value <= 2 * central {
        return false;
    }
    let close = |k: usize| {
        (k % (SIDE / 2)).abs_diff(peak % (SIDE / 2)) <= 1
            && (k / (SIDE / 2)).abs_diff(peak / (SIDE / 2)) <= 1
    };
    let mut inside = 0u64;
    let mut outside = 0u64;
    let mut rest = [*other[0], *other[1]];
    for k in 0..CELLS {
        let residual = u64::from(difference(other, k)).pow(2);
        if close(k) {
            inside += residual;
            // Zero the local transition in both clips. No pixels cross decks.
            for deck in 0..2 {
                rest[deck][k] = center[deck][k];
            }
        } else {
            outside += residual;
        }
    }
    inside > outside && transition(&[*center[0], rest[0]], &[*center[1], rest[1]])
}

fn checked_edges(a: &[Grid], b: &[Grid], i: usize, j: usize, eligible: bool) -> bool {
    let start = i == 0 || j == 0;
    let end = i + 1 == a.len() || j + 1 == b.len();
    let prev = start || transition(&a[i - 1..], &b[j - 1..]);
    let next = end || transition(&a[i..], &b[j..]);
    if prev && next {
        return true;
    }
    if !eligible || start || end || prev == next {
        return false;
    }
    let other = if prev {
        [&a[i + 1], &b[j + 1]]
    } else {
        [&a[i - 1], &b[j - 1]]
    };
    localized([&a[i], &b[j]], other)
}
