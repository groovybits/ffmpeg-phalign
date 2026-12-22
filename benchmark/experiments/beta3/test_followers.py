# SPDX-License-Identifier: LGPL-2.1-or-later
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import follower_stress as probe


class TestFollow(unittest.TestCase):
    def test_known_false_recoveries(self):
        rows = probe.lines(probe.HERE / 'v48-followers.jsonl')
        with redirect_stdout(io.StringIO()):
            counts = probe.verify(rows)
        self.assertEqual(counts['pilot', 'loose', 'false'], 1)
        self.assertEqual(counts['pilot', 'strict', 'false'], 0)
        self.assertEqual(counts['challenge', 'strict', 'false'], 2)
        self.assertEqual(counts['challenge', 'strict', 'clean'], 6)

    def test_missing_position_does_not_shorten_the_experiment(self):
        rows = probe.lines(probe.HERE / 'v48-followers.jsonl')
        rows[0]['signal'].pop()
        with self.assertRaises(ValueError):
            probe.verify(rows)


if __name__ == '__main__':
    unittest.main()
