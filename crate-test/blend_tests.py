# SPDX-License-Identifier: LGPL-2.1-or-later
"""Local checks for the spatial and temporal gates and attribution rules."""
from collections import Counter
import unittest

import numpy as np

from blend_cases import SIZE
from blend_grid import color_evidence, grid, regions
from blend_measure import swap
from blend_report import grade, near


class SpatialTests(unittest.TestCase):
    def test_grid_edges(self):
        raw = np.zeros((5, SIZE), dtype=np.uint8)
        pixels = raw[2, :36864].reshape(144, 256)
        pixels[47, 85] = 10
        pixels[48, 86] = 20
        pixels[96, 171] = 30
        totals = regions(raw.tobytes())
        np.testing.assert_array_equal(totals[1], np.diag([10, 20, 30]))
        np.testing.assert_array_equal(totals[1], totals[2])

    def test_shared_edge(self):
        v = [0.] * 165
        v[57:61] = [40, 50, 171, 96]
        motion = np.zeros((2, 2, 3, 3), dtype=np.int64)
        motion[0, 0, 2, 2] = 2000
        self.assertTrue(near(grid(v, motion)))
        motion[1, 1, 2, 2] = 2000
        self.assertFalse(near(grid(v, motion)))

    def test_chroma_motion_must_be_one_sided(self):
        raw = np.zeros((5, SIZE), dtype=np.uint8)
        still = raw.tobytes()
        raw[2, 46080+128+1] = 30
        moving = raw.tobytes()
        hint = {('Cr', 'near'): (1, 1)}
        self.assertFalse(near(color_evidence(hint, [moving, moving], 2, 2)))
        self.assertFalse(near(color_evidence(hint, [still, still], 2, 2)))
        for pair in ([moving, still], [still, moving]):
            self.assertEqual(color_evidence(hint, pair, 2, 2), hint)

    def test_do_not_credit_wrong_plane_or_control(self):
        change = np.zeros(SIZE, dtype=bool)
        change[36864+128+1] = True
        hit = {('Cb', 'near'): (1, 1)}
        for flag, twin, expected in ((hit, {}, 1), (hit, hit, 0),
                                     ({('Cb', 'near'): (8, 8)}, {}, 0),
                                     ({('Cr', 'near'): (1, 1)}, {}, 0),
                                     ({('fit', 'near'): None}, {}, 0)):
            stats = Counter()
            grade(stats, 'chroma_mark', flag, change, twin, False)
            self.assertEqual(stats['credit'], expected)

    def test_order(self):
        v = list(range(165))
        self.assertEqual(swap(swap(v)), v)
        self.assertEqual(swap(v)[61], 101)
        self.assertEqual(swap(v)[18], -18)
        self.assertEqual(swap(v)[21], 21)


if __name__ == '__main__':
    unittest.main()
