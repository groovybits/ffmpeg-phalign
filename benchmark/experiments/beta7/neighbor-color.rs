// SPDX-License-Identifier: LGPL-2.1-or-later
// A retry may disregard a 3x3 cell square in the neighboring transition only.
// Inspect every original plane at the candidate itself before allowing that retry.
#[derive(Clone, Copy)]
pub(crate) struct Center<'a> {
    pub pictures: [&'a [u8]; 2],
    pub size: (usize, usize),
}

impl Center<'_> {
    fn clear(self, i: usize, j: usize) -> bool {
        let (w, h) = self.size;
        if !(32..=8192).contains(&w) || !(32..=8192).contains(&h) || w % 2 != 0 || h % 2 != 0 {
            return false;
        }
        let y = w * h;
        let len = 3 * y / 2;
        let [Some(a), Some(b)] = [0, 1].map(|d| self.pictures[d].chunks_exact(len).nth([i, j][d]))
        else {
            return false;
        };
        for (base, scale) in [(0, 1), (y, 2), (y + y / 4, 2)] {
            let (width, height, dx, dy, step) =
                (w / scale, h / scale, 12 / scale, 8 / scale, 4 / scale);
            let last_x = width - dx;
            let last_y = height - dy;
            for top in (0..last_y).step_by(step).chain([last_y]) {
                for left in (0..last_x).step_by(step).chain([last_x]) {
                    let mut change = 0i32;
                    for row in top..top + dy {
                        let start = base + row * width + left;
                        for p in start..start + dx {
                            change += i32::from(a[p]) - i32::from(b[p]);
                        }
                    }
                    if change.unsigned_abs() as usize > 4 * dx * dy {
                        return false;
                    }
                }
            }
        }
        true
    }
}
