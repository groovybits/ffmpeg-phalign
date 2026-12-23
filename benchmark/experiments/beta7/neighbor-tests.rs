// SPDX-License-Identifier: LGPL-2.1-or-later
#[cfg(test)]
mod isolated_tests {
    use super::*;

    fn sources<'a>(a: &'a [u8], b: &'a [u8]) -> Center<'a> {
        Center {
            pictures: [a, b],
            size: (64, 48),
        }
    }

    #[test]
    fn healthy_comparisons_need_no_retry() {
        let a = [[100; CELLS], [104; CELLS], [108; CELLS]];
        assert!(checked_edges(&a, &a, 1, 1, false, None));
        assert!(checked_edges(&a, &a, 0, 0, false, None));
        assert!(checked_edges(&a, &a, 2, 2, false, None));
        assert!(!checked_edges(&a, &[[100; CELLS]; 3], 1, 1, true, None));
    }

    #[test]
    fn localized_error_needs_other_motion_and_original_center() {
        let mut a = [[300; CELLS]; 3];
        for k in (0..CELLS).step_by(3) {
            a[0][k] -= 2;
            a[2][k] += 2;
        }
        let mut b = a;
        b[2][80] += 80;
        let full = vec![128; 64 * 48 * 3 / 2 * 3];
        let color = sources(&full, &full);
        assert!(!checked_edges(&a, &b, 1, 1, false, Some(color)));
        assert!(!checked_edges(&a, &b, 1, 1, true, None));
        assert!(checked_edges(&a, &b, 1, 1, true, Some(color)));
        assert!(checked_edges(&b, &a, 1, 1, true, Some(color)));
        let mut altered = full.clone();
        altered[64 * 48 * 3 / 2..64 * 48 * 3].fill(136);
        assert!(!checked_edges(
            &a,
            &b,
            1,
            1,
            true,
            Some(sources(&full, &altered))
        ));
        b[0][188] += 80;
        assert!(!checked_edges(&a, &b, 1, 1, true, Some(color)));
        a.reverse();
        b.reverse();
        b[2] = a[2];
        assert!(checked_edges(&a, &b, 1, 1, true, Some(color)));
    }

    #[test]
    fn static_surroundings_and_diffuse_differences_fail() {
        let a = [[100; CELLS]; 3];
        let mut b = a;
        b[2][0] += 99;
        let full = vec![128; 64 * 48 * 3 / 2 * 3];
        assert!(!checked_edges(
            &a,
            &b,
            1,
            1,
            true,
            Some(sources(&full, &full))
        ));
        let center = [100; CELLS];
        let moved = [105; CELLS];
        let changed = [140; CELLS];
        assert!(!localized([&center, &center], [&moved, &changed]));
    }

    #[test]
    fn guards_all_planes_and_last_patch() {
        let a = vec![128; 64 * 48 * 3 / 2];
        for (end, w, h) in [(3072, 64, 8), (3840, 32, 4), (4608, 32, 4)] {
            let mut b = a.clone();
            for y in 0..h {
                b[end - (y + 1) * w..end - y * w].fill(136);
            }
            assert!(!sources(&a, &b).clear(0, 0));
            assert!(!sources(&b, &a).clear(0, 0));
        }
        assert!(sources(&a, &a).clear(0, 0));
        assert!(!sources(&a, &a).clear(0, 1));
        assert!(!sources(&a, &a[1..]).clear(0, 0));
    }
}
