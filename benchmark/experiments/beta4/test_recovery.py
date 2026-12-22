# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tests on the saved coordinates only. No media files are needed."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recovery import SAVED, fc, inputs, read, verify


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.baseline = inputs()
        cls.saved = read(SAVED)

    def reject(self, bad, message):
        with self.assertRaisesRegex(ValueError, message):
            verify(self.rows, self.baseline, bad)

    def test_complete(self):
        totals = verify(self.rows, self.baseline, self.saved)
        for label, values in (('development/all', (176, 15365, 8165, 37)),
                              ('evaluation/all', (210, 18354, 7934, 54)),
                              ('evaluation/two-quiet', (68, 5978, 367, 40))):
            v = totals[label]
            self.assertEqual((v['cases'], v['eligible'], v['prior'], v['empty_before']), values)
            self.assertEqual(v['correct'], v['prior'] + v['gained'])
            self.assertEqual(v['lost'] + v['wrong'] + v['extra'], 0)

    def test_incomplete(self):
        bad = deepcopy(self.saved)
        del bad['cases']['crew.avc']
        self.reject(bad, 'Incomplete')

    def test_trace_digest(self):
        bad = deepcopy(self.saved)
        bad['cases']['crew.avc']['sha256'] = '0' * 64
        self.reject(bad, 'digest')

    def test_wrong_time(self):
        bad = deepcopy(self.saved)
        n = 'akiyo.tff_wrong'
        bad['cases'][n] = read(fc.HERE/'v50.json')['cases'][n]
        self.reject(bad, 'Incorrect coordinate')

    def test_lost_pair(self):
        bad = deepcopy(self.saved)
        n = 'crew.identity'
        record = bad['cases'][n]
        trace = record['trace'] = deepcopy(record.get('trace', self.rows[n]['v42']))
        for k in ('pairs', 'steps', 'distance'):
            trace[k].pop()
        record['sha256'] = fc.fingerprint(trace)
        self.reject(bad, 'Lost correct coordinate')

    def test_changed_delta(self):
        bad = deepcopy(self.saved)
        bad['changes']['crew.identity'] = {'lost': [[0, 0]]}
        self.reject(bad, 'coordinate deltas')

    def test_changed_total(self):
        bad = deepcopy(self.saved)
        bad['totals']['evaluation/two-quiet']['gained'] += 1
        self.reject(bad, 'summary totals')


if __name__ == '__main__':
    unittest.main()
