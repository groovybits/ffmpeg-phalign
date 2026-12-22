# SPDX-License-Identifier: LGPL-2.1-or-later
"""Negative controls and regression tests for the two-sided center screen."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adjacent_swap as swap
import crew_rate as rate
import runcheck as runs
import side_residuals as sides
import sided_trials as trials
from sided_trials import lines


class Contributions(unittest.TestCase):
    def test_all_44_centers_stay_clean_during_ablation(self):
        rows = lines(sides.SAVED)
        crosses, response, differences = sides.verify(rows)
        self.assertEqual(crosses['all', 'y'], [44, 40, 23, 44])
        self.assertEqual(crosses['none', 'y'][0], 5)
        self.assertEqual(crosses['alone', 'y'][0], 42)
        self.assertEqual(crosses['skip', 'y'][0], 7)
        self.assertEqual(crosses['none', 'uv'][1], 44)
        self.assertEqual(response['y', 'other']['cases'], 80)
        self.assertEqual(response['y', 'all']['center'], 167)
        self.assertEqual(response['uv', 'all']['center'], 113)
        self.assertLess(differences[False, 15][1], 0)
        self.assertGreater(differences[True, 15][1], 0)

    def test_residual_identity(self):
        rows = lines(sides.SAVED)
        rows[0]['y'][0] += 6
        with self.assertRaisesRegex(ValueError, 'identity'):
            sides.verify(rows)

    def test_changed_context(self):
        rows = lines(sides.SAVED)
        rows[-1]['bitstream'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Crew'):
            sides.verify(rows)

    def test_no_mislabelled_controls(self):
        rows = lines(sides.SAVED)
        rows[0]['i'] += 1
        with self.assertRaisesRegex(ValueError, 'Wrong control'):
            sides.verify(rows)

    def test_counterfactual_targets_and_other_positions(self):
        counts = swap.verify(lines(swap.SAVED))
        for mode, kept, new, lost in [('previous', 41, 95, 8), ('center', 20, 10, 0),
                                      ('following', 5, 0, 2), ('delivery', 38, 104, 23)]:
            record = counts[mode]
            self.assertEqual(record['trials'], 44)
            self.assertEqual(record['kept'], kept)
            self.assertEqual(record['new_edits'], new)
            self.assertEqual(record['lost_other'], lost)
        self.assertEqual(counts['previous']['kept_with_new_blend'], 21)
        self.assertEqual(counts['previous']['kept_with_lost_clean'], 6)
        self.assertEqual(counts['following']['identical'], 1)

    def test_changed_trial(self):
        rows = lines(swap.SAVED)
        rows[0]['mode'] = 'center'
        with self.assertRaisesRegex(ValueError, 'Incorrect control'):
            swap.verify(rows)

    def test_exclusion_cannot_also_appear_in_output(self):
        rows = lines(swap.SAVED)
        rows[0]['removed'] = rows[0]['pairs']
        with self.assertRaisesRegex(ValueError, 'both kept'):
            swap.verify(rows)


class Comparisons(unittest.TestCase):
    def test_crew_rate_controls(self):
        rows = lines(rate.SAVED)
        scores = rate.verify(rows)
        self.assertEqual(len(rows), 32)
        self.assertTrue(all(r['v49'] == r['v50'] for r in rows))
        self.assertEqual(sum(s['visible'] for s in scores.values()), 16)
        self.assertEqual(sum(s['target_wrong'] for s in scores.values()), 15)
        self.assertEqual(sum(s['target_missed'] for s in scores.values()), 1)
        self.assertEqual(sum(s['other_wrong'] for s in scores.values()), 6)
        self.assertEqual(sum(s['correct'] for s in scores.values()), 1237)
        self.assertEqual(scores['qp', 'intra']['spill'], 0)
        self.assertEqual(scores['crf', 'g15']['decision_changed'], 2)
        self.assertTrue(all(r['types'][28] == 'B' for r in rows if r['spec'][1] == 'fixed'))
        rows[-1]['types'] = 'I'*43
        with self.assertRaisesRegex(ValueError, 'schedule changed'):
            rate.verify(rows)

    def test_fixed(self):
        changes, totals = runs.check_fixed()
        self.assertEqual(changes['crew.weak_mix'], ([(88, 88)], []))
        self.assertEqual(changes['news.weak_mix'], ([(63, 63)], []))
        for split, expected, correct in [('evaluation', 216, 8310), ('development', 181, 8572)]:
            self.assertEqual(totals[split]['cases'], expected)
            self.assertEqual(totals[split]['correct'], correct)
            self.assertEqual(totals[split]['lost'] + totals[split]['added_other'], 0)
        self.assertEqual(totals['evaluation']['mixed_accepted'], 29)

    def test_controls(self):
        rows = lines(runs.EXTRA)
        tally = runs.check_probes(rows)
        self.assertEqual(sum(r['cases'] for r in tally.values()), 178)
        self.assertEqual(sum(r['withheld'] for r in tally.values()), 2)
        rows[0][1]['title'] = ''
        with self.assertRaisesRegex(ValueError, 'Changed input'):
            runs.check_probes(rows)

    def test_additional_avc(self):
        rows = lines(trials.SAVED)
        tally = trials.verify(rows)
        self.assertEqual(tally['earlier']['withheld'], 2)
        self.assertEqual(tally['news']['withheld'], 1)
        self.assertEqual(tally['crew']['withheld'], 0)
        self.assertEqual(sum(r['kept'] for r in tally.values()), 51)
        self.assertFalse(any(r['vetoed'] for r in tally.values()))
        rows[0]['decoded'][1] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Changed control'):
            trials.verify(rows)
