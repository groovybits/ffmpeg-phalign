# SPDX-License-Identifier: LGPL-2.1-or-later
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nearby
import neighbor_limits as limits
import neighbor_visibility as visibility
import same_delivery as same
import weak_donors as donors
from pool_probes import lines


class TestRecoveryLimits(unittest.TestCase):
    def test_context_excludes_the_center(self):
        observations = [[0.0, 0.0, 0.0] for _ in nearby.FOLLOWERS]
        observations[0] = [-2.0, -0.01, -0.01]
        self.assertEqual(nearby.propose(observations), [nearby.FOLLOWERS[0]])
        observations[1][0] = 0.01
        self.assertEqual(nearby.propose(observations), [])
        observations[1][0] = float('nan')
        with self.assertRaisesRegex(ValueError, 'Invalid diagnostic'):
            nearby.propose(observations)

    def test_matcher_required_for_each_proposal(self):
        rows = lines(nearby.SAVED)
        counts = nearby.verify(rows)
        self.assertEqual(sum(c['cases'] for c in counts.values()), 270)
        self.assertEqual(counts['pilot']['clean'], 3)
        self.assertEqual(sum(c['false'] for c in counts.values()), 0)
        next(x for x in rows if x['proposals'])['result'] = None
        with self.assertRaisesRegex(ValueError, 'Missing check'):
            nearby.verify(rows)

    def test_no_overflow_and_same_integer_percent(self):
        a, b = bytes(range(256)), bytes(reversed(range(256)))
        for n in (1, 2, 12):
            self.assertEqual(donors.blend(a, b, n*4), donors.m.mix(a, b, n))
        self.assertEqual(donors.blend(a, a, 1), a)

    def test_rounded_and_changed_edits_are_separate(self):
        rows = lines(donors.SAVED)
        with redirect_stdout(io.StringIO()):
            counts = donors.verify(rows)
        self.assertEqual((counts['invisible'], counts['changed'], counts['false']), (10, 50, 21))
        self.assertEqual(counts['baseline'], 3)
        self.assertEqual(counts['same_all'], 5)

    def test_clocks_and_payloads(self):
        rows = lines(same.SAVED)
        pairs = list(same.twins(lines(donors.SAVED)))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(same.verify(rows, pairs), 5)
        rows[0]['pts'][15] -= 1
        with self.assertRaisesRegex(ValueError, 'Different clock'):
            same.verify(rows, pairs)
        rows = lines(same.SAVED)
        rows[0]['h264'][1] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Bad twin evidence'):
            same.verify(rows, pairs)

    def test_different_payloads_are_decoded(self):
        rows = lines(visibility.SAVED)
        cases = visibility.different(lines(limits.SAVED))
        self.assertEqual(len(rows), 332)
        with redirect_stdout(io.StringIO()):
            self.assertFalse(visibility.verify(rows, cases))
        self.assertEqual(sum(r['earlier'] > 0 for r in rows), 83)
        self.assertEqual(sum(r['later'] > 0 for r in rows), 324)
        self.assertTrue(all(r['luma'] for r in rows))
        rows[0]['frames'] = 0
        with self.assertRaisesRegex(ValueError, 'Changed visibility'):
            visibility.verify(rows, cases)

    def test_targets_are_recovered_from_the_actual_vetoes(self):
        self.assertEqual(len(list(limits.targets())), 44)
        rows = lines(limits.SAVED)
        with redirect_stdout(io.StringIO()):
            keys = limits.verify(rows)
        self.assertEqual(len(keys), 24)
        self.assertEqual(sum(r['identical'] for r in rows), 46)
        self.assertFalse(any(r['identical'] and r['parts_per_400'] == 4 for r in rows))
        self.assertIn(((36, 26, 0), 55), keys)
        self.assertIn(((24, 27, 0), 35), keys)
        next(row for row in rows if row['identical'])['changed_samples'] = 0
        with self.assertRaisesRegex(ValueError, 'Invalid source change'):
            limits.verify(rows)


if __name__ == '__main__':
    unittest.main()
