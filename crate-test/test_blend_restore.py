# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify the one-frame restoration labels and map accounting."""
import unittest

from blend_restore import SIZE, Y, counts, evidence


class RestoreTests(unittest.TestCase):
    def compare(self, changes):
        baseline = [bytes(SIZE)] * 7
        altered = baseline.copy()
        for k, channel in changes:
            sample = bytearray(altered[k])
            sample[channel] = 1
            altered[k] = bytes(sample)
        forward = evidence(baseline, altered, 3)
        self.assertEqual(forward, evidence(altered, baseline, 3))
        return forward

    def test_temporal_extent(self):
        self.assertEqual(self.compare([]), 'identical_clip')
        self.assertEqual(self.compare([(6, 0)]), 'outside_only')
        self.assertEqual(self.compare([(1, 0), (5, Y)]), 'neighbors_only')

    def test_planes(self):
        for offset in (Y, Y + Y//4, SIZE - 1):
            self.assertEqual(self.compare([(3, offset)]), 'color_window_only')
            self.assertEqual(self.compare([(3, offset), (2, 0)]), 'color_center_only')
        self.assertEqual(self.compare([(3, Y-1)]), 'luma_center')

    def test_keep_wrong_and_altered_separate(self):
        stats = counts({(0, 0), (2, 1), (4, 2)}, [0, 2, 3, 4], {1})
        self.assertEqual(stats, dict(correct=1, missed=2, eligible=3, altered=1,
                                     wrong=1, emitted=3))


if __name__ == '__main__':
    unittest.main()
