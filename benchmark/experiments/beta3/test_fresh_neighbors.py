# SPDX-License-Identifier: LGPL-2.1-or-later
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fresh_neighbors as fresh


class NeighborChecks(unittest.TestCase):
    def test_coordinate_changes_cannot_cancel(self):
        delta = fresh.compare({1, 3}, {2, 4}, {3, 4})
        self.assertEqual(delta, dict(lost=1, restored=1, excluded=1, new_wrong=1))

    def test_edited_and_clean_followers(self):
        self.assertEqual(len(fresh.FORWARD), 22)
        self.assertEqual(len(fresh.FOLLOWERS), 22)
        self.assertFalse((fresh.FORWARD | fresh.FOLLOWERS) & fresh.INTERRUPTION)
        self.assertFalse(fresh.FORWARD & fresh.FOLLOWERS)

    def test_saved_ledger_rejects_drift(self):
        records = fresh.lines(HERE/'fresh-v47.jsonl')
        totals = fresh.verify(records)
        self.assertEqual(totals['total']['cases'], 24)
        self.assertEqual(totals['total']['eligible'], 2088)
        tampered = deepcopy(records)
        tampered[0]['decoded'][1] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Different decoded inputs'):
            fresh.verify(tampered, records)
        tampered = deepcopy(records)
        tampered[0]['result']['pairs'][0][0] += 1
        with self.assertRaisesRegex(ValueError, 'Off-clock'):
            fresh.verify(tampered, records)


if __name__ == '__main__':
    unittest.main()
