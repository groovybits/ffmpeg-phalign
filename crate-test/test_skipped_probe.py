# SPDX-License-Identifier: LGPL-2.1-or-later
"""Synthetic checks for the diagnostic. No decoder is needed."""
import unittest

import numpy as np

from skipped_probe import H, W, opportunity, probe, summary


class SkipTest(unittest.TestCase):
    def test_clocks_and_boundaries(self):
        fast, slow = [600, 633, 667], [-30, 37]
        self.assertTrue(opportunity(fast, slow, 0, 0, 1))
        self.assertTrue(opportunity(fast, slow, 2, 1, -1))
        self.assertFalse(opportunity(fast, slow, 0, 0, -1))
        self.assertFalse(opportunity(fast, slow, 1, 0, 1))
        self.assertFalse(opportunity(fast, [-30, 3], 0, 0, 1))
        self.assertFalse(opportunity([600, 644, 667], slow, 0, 0, 1))
        self.assertFalse(opportunity(fast, [-30, 40], 0, 0, 1))

    def test_hidden_signal_and_common_offset(self):
        area = W*H
        zero = np.full(area*3//2, 120, dtype='u1')
        for start, w, h in [(0, W, H), (area, W//2, H//2), (area*5//4, W//2, H//2)]:
            for cell in range(9):
                r, c = divmod(cell, 3)
                top = start + (r*h//3+1)*w + c*w//3+1
                at = (top + np.arange(4)[:, None]*w + np.arange(4)).ravel()
                for sign in (-1, 1):
                    spike = zero.copy()
                    spike[at] = 120 + sign*100
                    base = zero.copy()
                    base[at] = 120 + sign*3
                    mix = zero.copy()
                    mix[at] = 120 + sign*10
                    for step in (1, -1):
                        fast, slow = [zero, spike, zero], [mix, base][::step]
                        pts = [[100, 133, 167], [0, 67]]
                        i, j = (0, 0) if step > 0 else (2, 1)
                        hit = probe([fast, slow], pts, i, j)
                        rev = probe([slow, fast], pts[::-1], j, i)
                        self.assertEqual(hit[0, step], rev[1, step])
                        self.assertEqual(hit[0, step], dict(tile=cell, direct=100_000, temporal=70_000))

    def test_absence_and_unsupported_motion(self):
        dark, light = [bytes([v])*(W*H*3//2) for v in (40, 160)]
        pts = [[0, 33, 67], [0, 67]]
        for fast in ([dark, dark, dark], [dark, light, light]):
            scores = summary(probe([fast, [light, dark]], pts, 0, 0))
            self.assertEqual(scores, dict(clocks=1, supported=0, direct=0, temporal=0))


if __name__ == '__main__':
    unittest.main()
