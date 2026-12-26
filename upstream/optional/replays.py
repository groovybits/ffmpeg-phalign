#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare two installed C libraries on unseen partial replays under identical flags."""
import argparse
import csv
from pathlib import Path
import sys
import tempfile

from accuracy import MODES, clip, decode, direct, library, score, video


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("current")
    args = parser.parse_args()
    versions = [("before", library(args.baseline)), ("after", library(args.current))]
    log = csv.writer(sys.stdout, lineterminator="\n")
    log.writerow(["gap", "repeated", "codec", "direction", "version", "unique_truth",
                  "correct", "missing", "wrong", "ambiguous"])
    # Examine the six-picture threshold, the local search limit, and an edit
    # with no competing run. The short controls are allowed to stay ambiguous.
    for seed, (gap, length) in enumerate(((180, 0), (160, 5), (91, 6), (90, 6), (211, 9),
                                          (503, 19), (750, 37), (1200, 24)), 51):
        media = list(clip(100, seed)) + list(clip(gap, seed + 100))
        assert len(set(media)) == len(media)
        a = list(range(100))
        b = a[:53] + list(range(100, len(media))) + a[53 - length:]
        with tempfile.TemporaryDirectory() as folder:
            x = Path(folder) / "ref.mkv"
            video(x, media[:100], "25")
            data_a = decode(x)
            for lossy in (False, True):
                codec = "h264" if lossy else "ffv1"
                y = Path(folder) / (codec + ".mkv")
                video(y, [media[i] for i in b], "25", lossy)
                data_b = decode(y)
                for direction, ids, other, left, right in (("ab", a, b, data_a, data_b),
                                                          ("ba", b, a, data_b, data_a)):
                    results = []
                    for label, batch in versions:
                        rows = direct(batch, left, right, MODES["file_recovery"] | 16)
                        result = score(ids, other, [(i, j) for i, j, _ in rows])
                        log.writerow([gap, length, codec, direction, label, *result])
                        results.append(result)
                    sys.stdout.flush()
                    before, after = results
                    assert after[1] >= before[1] and not after[3] and after[4] <= before[4], (
                        gap, length, codec, direction, results)
                    if length >= 6:
                        assert not after[4], (gap, length, codec, direction, after)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    main()
