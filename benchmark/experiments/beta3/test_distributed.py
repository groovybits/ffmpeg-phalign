# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validate the saved maps, timing and rejection controls without running an encoder."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import context_edges as contexts
import context_radius as radius
import suffix
import directional_edges as edges
import distributed
import isolated_donors as single
import quiet_tiles as tiles
from isolated_donors import lines


class SingleDonor(unittest.TestCase):
    def setUp(self):
        self.rows = lines(single.HERE/'isolated-v48.jsonl')
        self.impact = lines(single.HERE/'isolated-impact.jsonl')

    def test_target_and_indirect_changes(self):
        counts, movement = single.verify(self.rows, self.impact)
        self.assertEqual(counts['all']['cases'], 176)
        self.assertEqual(counts['all']['affected'], 76)
        self.assertEqual(counts['all']['admitted'], 9)
        self.assertEqual(counts['other']['admitted'], 6)
        self.assertEqual([counts['donor '+str(k)]['admitted'] for k in edges.OFFSETS], [1, 2, 1, 5])
        self.assertEqual(movement['clean removed']['local'], 36)
        self.assertEqual(movement['mixed added']['local'], 38)
        self.assertEqual(sum(c['local'] for c in movement.values()), 105)

    def test_every_change_required(self):
        with self.assertRaisesRegex(ValueError, 'Decision changed'):
            single.verify(self.rows, self.impact[:-1])
        with self.assertRaisesRegex(ValueError, 'Extra change'):
            single.verify(self.rows, self.impact*2)

    def test_local_evidence_cannot_disagree_with_center(self):
        next(x for x in self.impact if x['local'])['same'] = False
        with self.assertRaisesRegex(ValueError, 'Invalid local'):
            single.verify(self.rows, self.impact)

    def test_shifted_trial(self):
        self.rows[0]['offset'] *= -1
        with self.assertRaisesRegex(ValueError, 'Incorrect isolated'):
            single.verify(self.rows, self.impact)


class ContextTests(unittest.TestCase):
    def test_local_map_radius(self):
        rows = lines(radius.SAVED)
        counts, farthest = radius.verify(rows)
        self.assertEqual(counts[10], 53)
        self.assertEqual(counts[84], 0)
        self.assertEqual(farthest, (66, 124, 105, 66))
        rows[0]['changed'].append(120)
        with self.assertRaisesRegex(ValueError, 'Inconsistent sample masks'):
            radius.verify(rows)

    def test_frame_36_depends_on_context(self):
        records = lines(suffix.SAVED)
        self.assertEqual(suffix.verify(records), ([(36, True)], 26))
        lookup = {r['end']: suffix.positions(r['pairs']) for r in records}
        self.assertEqual(lookup[36] - lookup[35], {5, 15, 25, 30, 35, 45, 50, 55, 60, 75, 85, 95, 105})
        self.assertFalse(lookup[35] - lookup[36])
        for name in suffix.COUNTERFACTUALS:
            self.assertEqual(lookup[name], lookup[0])
        records[3]['suffix'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Changed suffix'):
            suffix.verify(records)


class Projections(unittest.TestCase):
    def test_direct_response_and_blind_ranking_differ(self):
        rows = lines(edges.SAVED)
        result = edges.verify(rows)
        self.assertEqual(result['all high contrast', 'center']['paired'], 176)
        self.assertLess(result['all high contrast', 'center']['ranking'], 0.58)
        rows[0]['clean'][0][0][0] *= -1
        with self.assertRaisesRegex(ValueError, 'Changed clean'):
            edges.verify(rows)

    def test_blank_windows_never_vote(self):
        with self.assertRaisesRegex(ValueError, 'Insufficient evidence'):
            edges.measure(edges.np.zeros((2, 5, 10, 10)))

    def test_history_changes_crew_response(self):
        rows = lines(contexts.SAVED)
        differences = contexts.verify(rows)
        self.assertLess(differences[False, 15][1, 0], 0)
        self.assertGreater(differences[True, 15][1, 0], 0)
        self.assertEqual(len(list(contexts.interruptions())), 7)
        rows[-1]['spec'][2] += 1
        with self.assertRaisesRegex(ValueError, 'Wrong clean position'):
            contexts.verify(rows)


class TiledEvidence(unittest.TestCase):
    def test_skips_and_new_encoders(self):
        rows = lines(tiles.SAVED)
        result = tiles.verify(rows)
        self.assertEqual(result['all']['withheld'], 9)
        self.assertEqual(result['all']['lost'], 0)
        self.assertEqual(result['all']['skips'], 40)
        self.assertEqual(result['all']['skipped_vetoes'], 0)
        self.assertEqual(result['further']['withheld'], 6)
        rows[0]['edited'] = [0]
        with self.assertRaisesRegex(ValueError, 'Incorrect trial'):
            tiles.verify(rows)

    def test_fixed_replay(self):
        result = distributed.fixed()
        self.assertEqual(result['evaluation']['cases'], 216)
        self.assertEqual(result['development']['cases'], 181)
        self.assertEqual(result['evaluation']['mixed_accepted'], 31)
        self.assertEqual(result['evaluation']['correct'], 8310)
        self.assertEqual(result['development']['correct'], 8572)

    def test_paired_controls(self):
        rows = lines(distributed.CONTROLS)
        totals = distributed.compare_all(rows)
        self.assertEqual(sum(c['cases'] for c in totals.values()), 178)
        self.assertFalse(any(c['lost'] or c['added_other'] for c in totals.values()))
        rows[-1][1]['decoded'][1] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'Control changed'):
            distributed.compare_all(rows)


if __name__ == '__main__':
    unittest.main()
