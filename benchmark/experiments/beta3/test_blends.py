# SPDX-License-Identifier: LGPL-2.1-or-later
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blends


def record(indices, distances):
    trace = dict(pairs=[[i, i] for i in indices], distance=distances,
                 steps=[[0, 0, 0] for _ in indices], hints=[0, 0],
                 pins=[str(len(indices)) * 64, 'a' * 64])
    return dict(trace=trace, sha256=blends.candidate.fingerprint(trace),
                cpu_us=[[1, 2], [3, 4]])


class BlendProof(unittest.TestCase):
    def setUp(self):
        self.row = dict(source='sample', case='mix', pts_ms=[list(range(6))] * 2,
                        lineage=[[0], [1, 2], [2], [], [1], [5]],
                        decoded_sha256=['a' * 64, 'b' * 64], unique=[[0, 0], [2, 2], [5, 5]])
        self.old = record([0, 1, 2, 3, 4], [1, 2, 3, 4, 5])
        self.row['v42'] = self.old.pop('trace')

    def test_remove_only_the_blend(self):
        stats = blends.compare(self.row, self.old, record([0, 2, 3, 4], [1, 3, 4, 5]))
        self.assertEqual((stats['withheld'], stats['correct'], stats['lost']), (1, 2, 0))
        self.assertEqual((stats['cli_us'], stats['graph_us']), (4, 6))

    def test_reject_other_coordinate_changes(self):
        for indices, reason in (([1, 2, 3, 4], 'lost a correct pair'),
                                ([0, 2, 3, 4, 5], 'added a coordinate'),
                                ([0, 1, 2, 4], 'non-blend'),
                                ([0, 1, 2, 3], 'non-blend')):
            with self.subTest(indices=indices), self.assertRaisesRegex(ValueError, reason):
                blends.compare(self.row, self.old, record(indices, [i + 1 for i in indices]))

    def test_compare_distances_by_coordinate(self):
        with self.assertRaisesRegex(ValueError, 'distance changed'):
            blends.compare(self.row, self.old, record([0, 2, 3, 4], [1, 2, 3, 4]))

    def test_reject_modified_trace(self):
        item = record([0, 2, 3, 4], [1, 3, 4, 5])
        item['trace']['pins'].reverse()
        with self.assertRaisesRegex(ValueError, 'trace mismatch'):
            blends.compare(self.row, self.old, item)


if __name__ == '__main__':
    unittest.main()
