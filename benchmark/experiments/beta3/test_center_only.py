# SPDX-License-Identifier: LGPL-2.1-or-later
import unittest
import center_only as test


class CenterOnly(unittest.TestCase):
    def test_floor_and_symmetry(self):
        for sign in (-1, 1):
            self.assertEqual(test.flags([sign*30000, 0, sign*29999, 0], [0]*4), [1]*4)
            self.assertEqual(test.flags([sign*30000, 0, sign*30000, 0], [0]*4), [0]*4)
            self.assertEqual(test.flags([sign*29999, 0, 0, 0], [0]*4), [0]*4)

    def test_exclude_already_admitted(self):
        result = test.saved()
        self.assertEqual(result['all', 'already_admitted']['trials'], 9)
        for key, values in [('clean', [44, 21, 4, 2, 0]), ('new_false', [167, 58, 13, 7, 0])]:
            columns = ['trials', 'omit_prior', 'center_y', 'omit_prior_uv', 'center_uv']
            self.assertEqual([result['all', key][name] for name in columns], values)
            for name in columns:
                self.assertEqual(result['all', key][name],
                                 result['known_twin', key][name] + result['other', key][name])
        self.assertEqual(result['other', 'clean']['omit_prior'], 15)
        self.assertEqual(result['other', 'new_false']['omit_prior'], 40)
