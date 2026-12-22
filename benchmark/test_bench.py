# SPDX-License-Identifier: LGPL-2.1-or-later
import tempfile
import unittest
from pathlib import Path

import bench
import fields
import media
import score
import transport


class Protocol(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(len(bench.BY_ID), len(bench.SOURCES))
        self.assertEqual(len(set(s["sha256"] for s in bench.SOURCES)), len(bench.SOURCES))
        for row in bench.SOURCES:
            self.assertTrue(row["url"].startswith("https://"))
            self.assertLess(row["bytes"], 68_000_000)
            if "other" in row:
                other = bench.BY_ID[row["other"]]
                self.assertNotEqual(row["sha256"], other["sha256"])
                for key in ["track", "split"]:
                    self.assertEqual(row[key], other[key])
        self.assertEqual(len(fields.cases("progressive")), 12)

    def test_refuse_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / "a").write_bytes(b"bad")
            row = dict(file="a", bytes=3, sha256="0"*64, track="core")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                media.source(row, path, path, True, 0)
            with self.assertRaisesRegex(ValueError, "Insufficient"):
                media.room(path, 10**30)

    def test_competing_pairs(self):
        ref = [b"0", b"1", b"2", b"2", b"4", b"5", b"6"]
        truth = [[0], [1], [1], [2], [4, 5], [], [5], [6]]
        pairs = [(0, 0), (1, 2), (3, 3), (4, 4), (5, 5), (6, 6)]
        s, good = score.score(ref, truth, pairs)
        self.assertEqual(good, {(0, 0)})
        self.assertEqual(s["eligible"], 3)
        self.assertEqual([s[k] for k in ("repeated_on_time", "ambiguous", "mixed_accepted",
                                        "foreign_accepted", "wrong_time", "one_off")], [1]*6)
        self.assertEqual(s["instants_found"], 2)

    def test_parity_and_ceilings(self):
        ref = list(range(120))
        truth = [[i ^ 1] for i in ref]
        s, _ = score.score(ref, truth, [(i, i) for i in ref])
        self.assertEqual((s["wrong_time"], s["ceiling"]), (120, 60))
        _, truth, *rest = media.progressive(ref, "pulldown_32")
        self.assertEqual(truth[:5], [[0], [0], [0], [1], [1]])
        s, _ = score.score(ref, truth, [(i, (5*i+1)//2) for i in ref])
        self.assertEqual((s["eligible"], s["instants_found"]), (0, 120))

    def test_transport_edit_bounds(self):
        # All of these must fail before reading or writing any media.
        invalid = [[(-1, 2)], [(1, 1)], [(3, 2)], [(8, 49)], [(3, 7), (6, 9)],
                   [(9, 11), (1, 3)], [(False, 2)], [(1, 2.5)]]
        for cuts in invalid:
            with self.subTest(cuts=cuts), self.assertRaisesRegex(ValueError, "Invalid deletion"):
                transport.encode(None, None, transport.CASES[0], True, cuts=cuts)
        with self.assertRaisesRegex(ValueError, "Empty delivery"):
            transport.encode(None, None, transport.CASES[0], True, cuts=[(0, 48)])
        with self.assertRaisesRegex(ValueError, "Invalid deletion"):
            transport.encode(None, None, transport.CASES[0], False, cuts=[(10, 15)])

    def test_edits(self):
        ref = list(range(120))
        for case in ("gap_48", "drop_one", "head_trim", "freeze", "blackout", "ad_insert",
                     "replay", "30_to_25", "half_rate", "variable_pts", "clock_drift"):
            data, truth, _, _, pts, boundary = media.progressive(ref, case, [-1]*120)
            for f, g in zip(data, truth, strict=True):
                if g:
                    self.assertEqual(g, [f])
            if pts:
                self.assertEqual(pts[0], 83)
                self.assertGreater(max(b-a for a, b in zip(pts, pts[1:])), 60)
            if boundary is not None:
                pairs = [(truth[j][0], j) for j in range(boundary+1, len(data))]
                self.assertEqual(score.score(ref, truth, pairs, boundary)[0]["relock"], 1)

    def test_gains_and_losses(self):
        result = score.paired([1, 2, 3], [[0], [1], [2]],
                              {"beta2": [(0, 0), (1, 2)], "regional": [(1, 1), (2, 2)]})
        self.assertEqual(result["delta"], dict(gained=2, lost=1, removed_other=1, added_other=0))


if __name__ == "__main__":
    unittest.main()
