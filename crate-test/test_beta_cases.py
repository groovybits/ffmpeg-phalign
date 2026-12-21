# SPDX-License-Identifier: LGPL-2.1-or-later
"""No codec, matching binaries or private inputs needed."""
import unittest

import beta_cases as cases
from beta_eval import recovery, score


class Tests(unittest.TestCase):
    def test_lock(self):
        self.assertEqual(cases.verify(), cases.LOCK.read_text().strip())

    def test_lineage(self):
        counts = [0, 0, 0]
        for spec, (ref, enc), (pcm, other) in cases.cases():
            labels = {bytes(frame): i for i, frame in enumerate(ref)}
            self.assertEqual(len(labels), len(ref))
            for j, i in enumerate(spec['video_ids']):
                expected = i if i < len(ref) and j not in spec['altered'] else None
                self.assertEqual(labels.get(bytes(enc[j])), expected)
            sounds = {bytes(block): i for i, block in enumerate(pcm)}
            self.assertEqual(len(sounds), len(pcm))
            for block, i in zip(other, spec['pcm_ids'], strict=True):
                self.assertEqual(sounds.get(bytes(block)), i if 0 <= i < len(pcm) else None)
                self.assertEqual(not block.any(), i == -1)
            counts[0] += 1
            counts[1] += len(cases.eligible(spec))
            counts[2] += len(spec['cuts'])
        self.assertEqual(counts, [24, 1888, 28])

    def test_classes(self):
        spec = dict(video_ids=[0, 1, 1, 3, 104, 5, 6], altered=[3])
        self.assertEqual(score(spec, {(0, 0), (1, 1), (2, 3), (3, 4), (4, 5)}),
                         dict(eligible=3, correct=1, missed=2, wrong_time=2,
                              altered=1, ambiguous=1))

    def test_next_cut_censors(self):
        spec = dict(video_ids=[0, 1, 2, 3, 4, 5], altered=[], fps=[30, 30],
                    cuts=[[1, 'picture'], [3, 'sound']])
        events = recovery(spec, dict(one={(0, 0), (1, 2), (4, 4)}, two={(1, 1), (3, 3)}))
        self.assertEqual([r['delay_ticks'] for r in events],
                         [dict(one=None, two=0), dict(one=1, two=0)])


if __name__ == '__main__':
    unittest.main()
