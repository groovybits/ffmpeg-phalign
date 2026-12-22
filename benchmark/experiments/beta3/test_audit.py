# SPDX-License-Identifier: LGPL-2.1-or-later
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit as a


class Ledger(unittest.TestCase):
    def setUp(self):
        self.row = dict(pts_ms=[[0,33,67],[83,116,150,183,216]],
                        decoded_sha256=['a'*64,'b'*64],unique=[[0,0]],
                        lineage=[[0],[1],[1],[1,2],[]])
        f=dict(distance=[3], steps=[[0,0,0]], output_sha256=['a'*64,'b'*64],
               hints=1,cpu_us=[100,90],pts_us=[[0,33000,67000],[0,33000,67000,100000,133000]])
        b=copy.deepcopy(f)
        b['pts_us'].reverse()
        b['output_sha256'].reverse()
        self.row['audit']=dict(forward=f,reverse=b)

    def test_normalize_each_origin_once(self):
        a.audit(self.row,{(0,0)})
        self.row['audit']['reverse']['pts_us'][0][1]+=83000
        with self.assertRaises(ValueError):
            a.audit(self.row,{(0,0)})

    def test_both_pins_required(self):
        self.row['audit']['reverse']['output_sha256'][1]='c'*64
        with self.assertRaises(ValueError):
            a.audit(self.row,{(0,0)})

    def test_reversed_distance(self):
        self.row['audit']['reverse']['distance'][0]=0
        with self.assertRaises(ValueError):
            a.audit(self.row,{(0,0)})

    def test_repeat_cannot_be_unique(self):
        a.validate_truth(self.row)
        self.row['unique'].append([1,1])
        with self.assertRaises(ValueError):
            a.validate_truth(self.row)

    def test_empty_and_crossing_paths(self):
        self.assertEqual(a.checked_pairs(self.row,[]),set())
        for bad in ([[0,1],[1,1]],[[0,2],[1,0]],[[0,0],[3,1]],[[1,-1]]):
            with self.assertRaises(ValueError):
                a.checked_pairs(self.row,bad)

    def test_no_netting_losses_against_gains(self):
        d=a.delta({(0,0),(1,1)},{(0,0),(1,2)},{(1,1),(2,3)})
        self.assertEqual(d,dict(gained=[(1,1)],lost=[(0,0)],
                                added_other=[(2,3)],removed_other=[(1,2)]))

    def test_mixed_repeated_foreign_and_wrong(self):
        pairs={(0,0),(1,1),(2,2),(2,3),(1,4)}
        groups=a.classify(self.row,pairs)
        self.assertEqual(groups,dict(correct={(0,0)},mixed_accepted={(2,3)},
                         repeated_on_time={(1,1)},wrong_time={(2,2)},foreign_accepted={(1,4)}))

    def test_partial_run_is_incomplete(self):
        with self.assertRaises(ValueError):
            a.summary([])


if __name__=='__main__':
    unittest.main()
