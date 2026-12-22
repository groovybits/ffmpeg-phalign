# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test the rejection evidence against the paired benchmark maps."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import votes


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.rows = votes.lines(votes.SAVED)

    def test_controls_and_variants(self):
        self.assertEqual(len(self.rows), 205)
        result = votes.verify(self.rows)
        self.assertEqual(result['control', 'clean'], dict(held=44, dependent=40, distant=39))
        self.assertEqual(result['control', 'recurring'], dict(held=34, dependent=31, distant=31))
        self.assertEqual(result['variant', 'single'], dict(held=167, dependent=144, distant=138))
        self.assertEqual(result['variant', 'recurring']['dependent'], 1795)

    def test_shared_support(self):
        self.assertEqual(votes.compare_prefix(self.rows), (13, 13))
        next(row for row in self.rows if row['case'] == 'prefix-36')['center'][1] = True
        with self.assertRaisesRegex(ValueError, 'Expected strength change'):
            votes.compare_prefix(self.rows)

    def test_duplicate_window(self):
        self.rows[0]['windows'].append(self.rows[0]['windows'][0])
        with self.assertRaisesRegex(ValueError, 'Duplicate window'):
            votes.verify(self.rows)

    def test_unsupported_veto(self):
        self.rows[0]['windows'].clear()
        with self.assertRaisesRegex(ValueError, 'Unexplained veto'):
            votes.verify(self.rows)

    def test_insufficient_support(self):
        self.rows[0]['windows'][0][6].pop(2)
        with self.assertRaisesRegex(ValueError, 'Incorrect supporters'):
            votes.verify(self.rows)
