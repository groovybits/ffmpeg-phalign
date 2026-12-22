# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exercise the paired regression gate offline with python3 -IB test_verify.py."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify


def identity(old):
    return dict(verify.inputs(old), pairs=copy.deepcopy(old.get('after', old.get('pairs'))),
                ticker=old.get('ticker', []), wrong=old['wrong'].copy())


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.old = next(r for r in verify.frozen('fresh') if r['wrong'])
        self.new = identity(self.old)

    def compare(self):
        return verify.validate('fresh', self.old, self.new)

    def test_identity(self):
        for group in verify.FILES:
            for old in verify.frozen(group):
                _, _, removed = verify.validate(group, old, identity(old))
                self.assertFalse(removed)

    def test_reject_mixed(self):
        wrong = self.new['wrong'].pop()
        self.new['pairs'].remove(wrong)
        self.assertEqual(self.compare()[2], {tuple(wrong)})

    def test_lost_good(self):
        good = next(p for p in self.new['pairs'] if p not in self.new['wrong'])
        self.new['pairs'].remove(good)
        self.assertRaisesRegex(ValueError, 'Lost correct', self.compare)

    def test_new_coordinate(self):
        gap = min(verify.GOLD - verify.coords(self.new['pairs']) - verify.coords(self.old['edits']))
        self.new['pairs'].append(list(gap))
        self.new['pairs'].sort()
        self.assertRaisesRegex(ValueError, 'New coordinates', self.compare)

    def test_fake_rejection(self):
        self.new['wrong'].pop()
        self.assertRaisesRegex(ValueError, 'label', self.compare)

    def test_swapped_inputs(self):
        self.new['streams'] = self.new['streams'][::-1]
        self.assertRaisesRegex(ValueError, 'Input drift', self.compare)

    def test_duplicate(self):
        self.new['pairs'].append(self.new['pairs'][-1])
        self.assertRaisesRegex(ValueError, 'match', self.compare)


if __name__ == '__main__':
    unittest.main()
