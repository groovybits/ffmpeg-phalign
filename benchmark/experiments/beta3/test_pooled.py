# SPDX-License-Identifier: LGPL-2.1-or-later
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pool_probes as probes


class PooledEvidence(unittest.TestCase):
    def test_counts_include_regressions_in_retained_cases(self):
        totals=probes.verify(probes.lines(probes.HERE/'v47-probes.jsonl'))
        self.assertEqual(sum(v['cases'] for v in totals.values()),178)
        self.assertEqual(sum(v['withheld'] for v in totals.values()),75)
        self.assertEqual(totals['later']['correct'],1569)
        self.assertEqual(totals['dual']['withheld'],8)
        self.assertEqual(totals['challenge']['withheld'],21)

    def test_reject_a_loss_even_with_rebalanced_counts(self):
        item=dict(pairs=[[3,3],[4,4]],stats=dict(accepted=2,correct=1,eligible=119,mixed_accepted=1))
        losing=dict(pairs=[[4,4]],stats=dict(accepted=1,correct=0,eligible=119,mixed_accepted=1))
        with self.assertRaisesRegex(ValueError,'Lost a clean'):
            probes.delta(item,losing,[4])
        with self.assertRaisesRegex(ValueError,'New pair'):
            probes.delta(losing,item,[4])

    def test_only_new_exclusions_can_be_attributed_to_this_change(self):
        before=dict(pairs=[[4,4]],removed=[[3,3]],
                    stats=dict(accepted=1,correct=0,eligible=118,mixed_accepted=1))
        after=dict(pairs=[],removed=[[4,4]],
                   stats=dict(accepted=0,correct=0,eligible=118,mixed_accepted=0))
        with self.assertRaisesRegex(ValueError,'Wrong exclusions'):
            probes.delta(before,after,[3,4])
        after['removed'].insert(0,[3,3])
        self.assertEqual(probes.delta(before,after,[3,4])['withheld'],1)

    def test_rounding_separates_linear_motion_on_an_ideal_reference(self):
        import rounding
        import numpy as np
        rng = np.random.default_rng(47)
        reference=rng.integers(0,256,(120,8,8)).astype(float)
        idx=np.array(probes.edits('later',12))+1
        delivery=reference.copy()
        change=reference[idx-1]-reference[idx]
        delivery[idx]+=.01*change
        self.assertAlmostEqual(rounding.estimate(reference,delivery),0.)
        delivery[idx]=reference[idx]+np.floor((change+50)/100)
        self.assertAlmostEqual(rounding.estimate(reference,delivery),1.)
        with self.assertRaisesRegex(ValueError,'No motion'):
            rounding.estimate(reference*0,reference*0)

    def test_following_residual_reverses_on_input_swap(self):
        import uncertainty
        import numpy as np
        a,b=np.random.default_rng(11).normal(size=(2,8,4,6))
        np.testing.assert_allclose(uncertainty.response(a,b),-uncertainty.response(b,a))
        np.testing.assert_array_equal(uncertainty.response(a,a),np.zeros(6))


if __name__=='__main__':
    unittest.main()
