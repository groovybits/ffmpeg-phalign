# SPDX-License-Identifier: LGPL-2.1-or-later
from contextlib import redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import moving_controls as controls
import tile_check as check


class MovingTiles(unittest.TestCase):
    def test_require_independent_whole_frame_support(self):
        sums = check.read(HERE/'tile-sums.json')
        base, free, guarded = check.predict(sums['news.hevc10'])
        self.assertEqual(free-base, {(i,i) for i in [72,82,87,92,97,102,107]})
        self.assertEqual(guarded, base)
        base, _, guarded = check.predict(sums['portrait-active.weak_mix'])
        self.assertEqual(guarded-base, {(i,i) for i in [88,98,103,108,113]})

    def test_reversing_inputs_keeps_the_same_exclusions(self):
        for sums in check.read(HERE/'tile-sums.json').values():
            flipped = deepcopy(sums)
            for _, whole, active in flipped.values():
                for m in (whole, active):
                    m[1],m[3] = -m[1],-m[3]
            self.assertEqual(check.predict(sums), check.predict(flipped))

    def test_compiled_controls(self):
        with redirect_stdout(io.StringIO()):
            counts = controls.verify(HERE/'moving-controls.jsonl', HERE/'v45-cadence.jsonl')
        for key, expected in [('original',(30,2541,370,29)), ('later',(32,2625,314,8)),
                              ('cadence',(28,2708,319,4))]:
            self.assertEqual(tuple(counts[key][k] for k in
                                   ('cases','correct','blends','withheld')), expected)
        self.assertEqual(counts['later/back']['withheld'], 8)

    def test_reject_clock_drift_even_if_counts_match(self):
        row = controls.lines(HERE/'moving-controls.jsonl')[0]
        row['v45']['pairs'][0][0] += 1
        with self.assertRaisesRegex(ValueError, 'Unexpected frame time'):
            controls.compare_control(row['v44'],row['v45'],row['edits'])


if __name__ == '__main__':
    unittest.main()
