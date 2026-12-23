// SPDX-License-Identifier: LGPL-2.1-or-later
#[cfg(test)]
mod magnitude_tests {
    use super::Center;

    #[test]
    fn opposite_changes_cannot_cancel() {
        let a = vec![128; 64 * 48 * 3 / 2];
        for (lo, hi) in [(0, 3072), (3072, 3840), (3840, 4608)] {
            let mut b = a.clone();
            for (k, byte) in b[lo..hi].iter_mut().enumerate() {
                *byte = if k % 2 == 0 { 120 } else { 136 };
            }
            for pictures in [[&a[..], &b[..]], [&b[..], &a[..]]] {
                let data = Center { pictures, size: (64, 48) };
                assert!(!data.clear(0, 0));
            }
        }
    }
}
