# SPDX-License-Identifier: LGPL-2.1-or-later
"""Negative controls for the fixed cohort and pair-by-pair checks."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from field_check import fixtures, read, SAVED, verify, check_change, fingerprint
from release_progress import SCOPE, scope
from field_controls import SAVED as CONTROLS, verify as verify_controls
import json


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = fixtures()
        cls.old = read(HERE/'v50.json')['cases']
        cls.new = read(SAVED)['cases']

    def test_membership_and_clocks(self):
        self.assertEqual(scope(self.rows), read(SCOPE))
        row = deepcopy(self.rows['crew.identity'])
        row['pts_ms'][0][3] += 1
        self.assertNotEqual(scope({'crew.identity': row})['crew.identity'], read(SCOPE)['crew.identity'])

    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            verify(self.rows, {k: r for k, r in self.new.items() if k != 'crew.avc'})

    def test_reintroduce_rejected_match(self):
        n = 'akiyo.tff_wrong'
        with self.assertRaisesRegex(ValueError, 'Unexpected new'):
            check_change(self.rows[n], self.new[n], self.old[n])

    def test_lose_good_pair(self):
        n = 'crew.identity'
        row = self.rows[n]
        bad = deepcopy(self.new[n])
        t = bad['trace'] = deepcopy(bad.get('trace', row['v42']))
        for key in ('pairs', 'distance', 'steps'):
            t[key].pop()
        bad['sha256'] = fingerprint(t)
        with self.assertRaisesRegex(ValueError, 'Lost good'):
            check_change(row, self.old[n], bad)

    def test_changed_digest(self):
        n = 'crew.identity'
        with self.assertRaisesRegex(ValueError, 'digest'):
            check_change(self.rows[n], self.old[n], dict(self.new[n], sha256='f'*64))

    def test_fresh_clock(self):
        rows = [json.loads(line) for line in CONTROLS.read_text().splitlines()]
        verify_controls(rows)
        rows[0]['pts_ms'][1][30] -= 1
        with self.assertRaisesRegex(ValueError, 'clock'):
            verify_controls(rows)


if __name__ == '__main__':
    unittest.main()
