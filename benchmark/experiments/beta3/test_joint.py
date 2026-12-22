# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check the v48 proofs without invoking a decoder or matcher."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import joint
import joint_probes as controls
from test_blends import record
from replay import score


class FixedMap(unittest.TestCase):
    def setUp(self):
        self.row = dict(source='test', case='mix', pts_ms=[list(range(6))] * 2,
                        lineage=[[0], [1, 2], [2], [], [3, 4], [5]],
                        decoded_sha256=['a' * 64, 'b' * 64], unique=[[0, 0], [2, 2], [5, 5]])
        self.old = record([0, 1, 3, 5], [1, 2, 4, 6])
        self.row['v42'] = self.old.pop('trace')

    def test_clean_recovery_and_exclusion_in_one_map(self):
        new = record([0, 2, 3, 5], [1, 3, 4, 6])
        stats = joint.compare(self.row, self.old, new)
        self.assertEqual((stats['gained'], stats['withheld'], stats['correct']), (1, 1, 3))
        self.assertEqual((stats['lost'], stats['added_other']), (0, 0))

    def test_no_net_change_can_still_be_unsafe(self):
        for indices, error in (([1, 2, 3, 5], 'lost clean'), ([0, 3, 4, 5], 'added false'),
                               ([0, 1, 2, 5], 'non-blend')):
            with self.subTest(indices=indices), self.assertRaisesRegex(ValueError, error):
                joint.compare(self.row, self.old, record(indices, [i + 1 for i in indices]))

    def test_retained_distances_follow_the_coordinates(self):
        with self.assertRaisesRegex(ValueError, 'retained distance'):
            joint.compare(self.row, self.old, record([0, 2, 3, 5], [1, 3, 5, 6]))

    def test_no_change_in_frozen_evidence(self):
        rows, prior = joint.baseline()
        totals = joint.verify(rows, prior, prior)
        self.assertEqual(totals['evaluation']['correct'], 8310)
        self.assertEqual(totals['development']['correct'], 8572)
        self.assertEqual(totals['evaluation']['mixed_accepted'], 36)
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            joint.verify(rows[1:], prior, prior)


def control(accepted, vetoes):
    ref = list(range(controls.m.N))
    truth = [[i, i + 1] if i in (1, 4) else [i] for i in ref]
    pairs = [(i, i) for i in accepted]
    return dict(pairs=pairs, stats=score.score(ref, truth, pairs)[0],
                removed=[[i, i] for i in vetoes])


class AdditionalControls(unittest.TestCase):
    def setUp(self):
        self.old = control([0, 1, 3], [2, 4])
        self.new = control([0, 2, 3], [1, 4])

    def test_simultaneous_gain_and_exclusion(self):
        change = controls.delta(self.old, self.new, [1, 4])
        self.assertEqual((change['gained'], change['withheld'], change['correct']), (1, 1, 3))
        self.assertEqual((change['lost'], change['added_other']), (0, 0))

    def test_rejects_substitutions_at_constant_counts(self):
        for new, reason in ((control([1, 2, 3], [0, 4]), 'lost clean'),
                            (control([0, 3, 4], [1, 2]), 'added blends')):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                controls.delta(self.old, new, [1, 4])

    def test_rejects_bad_veto_or_score(self):
        self.new['removed'].pop()
        with self.assertRaisesRegex(ValueError, 'pre-screen'):
            controls.delta(self.old, self.new, [1, 4])
        self.new['stats']['correct'] -= 1
        with self.assertRaisesRegex(ValueError, 'Score drift'):
            controls.delta(self.old, self.new, [1, 4])

    def test_controls_require_the_same_input(self):
        rows = [[kind, dict(inputs, v48=old)] for kind, inputs, _, old in controls.baseline()]
        totals = controls.verify(rows)
        self.assertEqual(sum(v['cases'] for v in totals.values()), 178)
        self.assertEqual(totals['challenge']['blends'], 736)
        rows[0][1]['decoded'][1] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'decoded input'):
            controls.verify(rows)


if __name__ == '__main__':
    unittest.main()
