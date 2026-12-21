# SPDX-License-Identifier: LGPL-2.1-or-later
"""Deterministic score and symmetry controls. No codecs or media required."""
import unittest

import numpy as np

from local_mix_probe import H, W, Y, evidence


class LocalMixTest(unittest.TestCase):
    def test_signed_contrast_and_symmetry(self):
        flat = np.full(Y * 3 // 2, 122, dtype='u1')
        for plane, start, w, h in [(0, 0, W, H), (1, Y, W//2, H//2), (2, 5*Y//4, W//2, H//2)]:
            for side in (0, 2):
                for sign in (-1, 1):
                    for row in range(3):
                        for col in range(3):
                            top = start + (row*h//3+1)*w + col*w//3+1
                            at = (top + np.arange(4)[:, None]*w + np.arange(4)).ravel()
                            bright, mixed = flat.copy(), flat.copy()
                            bright[at] = 122 + sign*100
                            mixed[at] = 122 + sign*7
                            a, b = [flat]*3, [mixed]*3
                            a[side] = bright
                            scores = evidence([a, b], (1, 1))
                            self.assertEqual(scores, evidence([b, a], (1, 1)))
                            self.assertEqual(scores['grid_yuv'], 70_000)
                            self.assertEqual(scores['grid_uv' if plane else 'grid_y'], 70_000)
                            self.assertEqual(scores['whole_y'], 0 if plane else 70_000)
                            self.assertEqual(evidence([a, [flat]*3], (1, 1))['grid_yuv'], 0)

    def test_no_motion_or_no_context(self):
        low, high = [bytes([level]) * (Y*3//2) for level in (50, 180)]
        for raw, pos in (([[low], [high]], (0, 0)),
                         ([[low]*3, [high]*3], (1, 1)),
                         ([[high, low, high], [high]*3], (1, 1))):
            self.assertFalse(any(evidence(raw, pos).values()))


if __name__ == '__main__':
    unittest.main()
