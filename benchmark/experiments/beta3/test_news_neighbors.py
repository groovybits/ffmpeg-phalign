# SPDX-License-Identifier: LGPL-2.1-or-later
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import news_neighbors as news


class NewsChecks(unittest.TestCase):
    def test_endpoints_and_interruption(self):
        plan = list(news.cases())
        self.assertEqual(len(set(plan)), 24)
        for _, name, _ in plan:
            targets, skips, donor = news.recipe(name)
            self.assertFalse(targets & skips)
            self.assertTrue(all(0 <= i+donor < news.m.N for i in targets))
        self.assertEqual(max(news.recipe('shift')[0]), 114)
        self.assertEqual(news.recipe('back')[0], set(range(7,118,5)))
        self.assertEqual(news.recipe('pause')[1], {58, 83, 93})

    def test_ledger_and_changed_input(self):
        rows = news.lines(HERE/'news-v47.jsonl')
        totals = news.verify(rows, rows)
        self.assertEqual(totals['total']['skips'], 17)
        self.assertEqual(totals['single']['cases'], 11)
        self.assertEqual(totals['0-forward-b3']['blends'], 16)
        altered = deepcopy(rows)
        altered[-1]['decoded'][1] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Changed decoded'):
            news.verify(altered, rows)
        with self.assertRaises(ValueError):
            news.verify(rows[:-1], rows)


if __name__ == '__main__':
    unittest.main()
