# SPDX-License-Identifier: LGPL-2.1-or-later
"""Injected hypotheses exercise the diagnostic alone, outside the measured maps."""
import unittest

from check import review, Y


def frame(i):
    # Two independent temporal patterns, with the canvas repeated spatially.
    y = bytes(16+(i*67+k*83+i*k*31) % 217 for k in range(256))
    uv = bytes(16+(i*57+k*43+i*k*17) % 219 for k in range(256))
    return y*(Y//256)+uv*(Y//512)


class Votes(unittest.TestCase):
    def setUp(self):
        self.a = [frame(i) for i in range(24)]
        self.pts = [round(i*1001/30) for i in range(24)]
        self.triplet = [(i,i) for i in range(10,13)]

    def audit(self, b, pairs, pts=None):
        clocks = [self.pts, pts or self.pts]
        direct = review([self.a,b], clocks, pairs)
        swap = review([b,self.a], clocks[::-1], [(j,i) for i,j in pairs])
        result = {k:v[0] for k,v in direct.items()}
        self.assertEqual(result, {(i,j):-v[0] for (j,i),v in swap.items()})
        return result

    def test_mistaken_link_in_either_direction(self):
        for d in (-1,1):
            links = [(i,i+d) for i,j in self.triplet]
            self.assertEqual(self.audit(self.a, links), {p:-d for p in links})

    def test_real_delay_and_rebased_time(self):
        delayed = [frame(40)]+self.a[:-1]
        self.assertFalse(self.audit(delayed, [(i,i+1) for i,j in self.triplet],
                                    [x+83 for x in self.pts]))

    def test_chroma_disagrees(self):
        delayed_luma = [frame(i-1)[:Y]+frame(i)[Y:] for i in range(len(self.a))]
        self.assertFalse(self.audit(delayed_luma, self.triplet))

    def test_lack_of_support(self):
        self.assertFalse(self.audit([self.a[0]]*24, self.triplet))
        delayed = [frame(40)]+self.a[:-1]
        self.assertFalse(self.audit(delayed, self.triplet[:2]))
        self.assertFalse(self.audit(delayed, [(i,i) for i in (10,11,13)]))
        self.assertFalse(self.audit(delayed, [(i,i) for i in range(3)]))

    def test_clock_discontinuity(self):
        delayed = [frame(40)]+self.a[:-1]
        pts = [t+100*(i >= 11) for i,t in enumerate(self.pts)]
        self.assertFalse(self.audit(delayed, self.triplet, pts))


if __name__ == "__main__":
    unittest.main()
