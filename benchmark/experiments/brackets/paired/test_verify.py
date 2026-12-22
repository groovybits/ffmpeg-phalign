# SPDX-License-Identifier: LGPL-2.1-or-later
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify as v


class TestProof(unittest.TestCase):
    def setUp(self):
        self.rows, self.context, self.toggle = [v.read(v.HERE,k) for k in ('measurements','context','isolate')]

    def test_counts(self):
        with redirect_stdout(StringIO()):
            caps, data, targets = v.report(self.rows)
            v.verify_context(self.rows, self.context, self.toggle)
        self.assertEqual(caps, [94092,82638,98216])
        self.assertEqual(len(targets), 8)
        self.assertEqual(len(data), 7)
        for group, numbers in {
            'AVC G15': (223,238,4,20), 'AVC G10/20': (420,468,28,48),
            'MPEG2 multi+clean': (453,472,1,44), 'Mobile h264': (46,117,4,12),
            'Mobile mpeg2video': (100,117,0,12), 'AVC single': (75,84,1,2),
            'MPEG2 single': (81,84,1,2)
        }.items():
            self.assertEqual(tuple(data[group][k] for k in ('good','eligible','wrong','edits')),numbers)
        self.assertEqual(data['AVC G10/20']['ideal_caught'],2)
        self.assertEqual(data['Mobile h264']['ideal_lost'],2)
        self.assertTrue(all(not d['ordinary_caught'] and not d['ordinary_lost'] for d in data.values()))

    def test_bad_pair(self):
        self.rows[0]['pairs'].pop()
        self.assertRaises(ValueError, v.audit, self.rows)

    def test_missing_case(self):
        self.assertRaises(ValueError, v.audit, self.rows[:-1])

    def test_context_change(self):
        self.context[4]['pairs'].remove([33,28])
        self.assertRaises(ValueError, v.verify_context, self.rows, self.context, self.toggle)

    def test_spillover(self):
        self.toggle[0]['changed_yuv'][2][27] = 1
        self.assertRaises(ValueError, v.verify_context, self.rows, self.context, self.toggle)


if __name__ == '__main__':
    unittest.main()
