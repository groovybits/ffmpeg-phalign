# SPDX-License-Identifier: LGPL-2.1-or-later
from contextlib import redirect_stdout
from pathlib import Path
import io
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prediction as p


class PredictionProof(unittest.TestCase):
    def setUp(self):
        self.rows = p.lines(p.HERE/'prediction.jsonl')

    def test_first_and_later_windows(self):
        with redirect_stdout(io.StringIO()):
            totals = p.verify(self.rows)
        for group, expected in [('first',(60,0,142)), ('later',(36,18,129))]:
            prev, new = [totals[group,k] for k in ('v45','v46')]
            self.assertEqual((prev['lost'],new['lost'],new['blends']),expected)
            self.assertEqual(prev['blends'],new['blends'])

    def test_no_credit_for_restoring_a_blend(self):
        row = self.rows[1]
        removed = row['v46']['removed']
        self.assertTrue(removed)
        row['v46']['pairs'].append(removed[0])
        with self.assertRaisesRegex(ValueError,'admitted a blend'):
            p.verify(self.rows)

    def test_no_quiet_loss_at_a_clean_center(self):
        row = self.rows[0]
        row['v46']['pairs'].remove(row['v45']['pairs'][0])
        with self.assertRaisesRegex(ValueError,'Lost an existing pair'):
            p.verify(self.rows)

    def test_report_the_open_failure(self):
        remaining = [(r['title'],r['period'],[j for _,j in r['v46']['removed']
                                              if j not in r['edits']]) for r in self.rows]
        self.assertEqual([(name,gop,len(ids)) for name,gop,ids in remaining if ids],
                         [('mobile',36,18)])


if __name__ == '__main__':
    unittest.main()
