"""Count changed samples in and around the selected tile. Evaluation only."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_patch_motion import HERE, decode, encode, fine, samples


def capture(target, crf):
    with TemporaryDirectory() as folder:
        path = Path(folder)/'delivery.mkv'
        small, _ = encode(path, target, crf, Fraction(30000, 1001))
        raw = np.frombuffer(b''.join(decode(path)), 'u1').reshape(len(target), -1)
        grid = np.frombuffer(b''.join(small), 'u1').reshape(len(target), 3, 32, 32)
        return raw, grid, fine(path)


def coverage(rows):
    points = {
        ('shuttle', 'pulse5', 28): [22],
        ('shuttle', 'blend5', 28): [19, 20],
        ('needle', 'pulse5', 28): [22],
        ('needle', 'pulse5', 39): [22],
        ('needle', 'blend5', 39): [19, 20],
    }
    clean = {}
    for row, item in zip(rows, samples(), strict=True):
        scene, case, q, _, target, _, _ = item
        key = (scene, case, q)
        assert key == (row['scene'], row['case'], row['crf'])
        if case == 'intact' and any((s, k) == (scene, q) for s, _, k in points):
            clean[scene, q] = capture(target, q)
        if key not in points:
            continue
        delivery = capture(target, q)
        delta = [x != y for x, y in zip(clean[scene, q], delivery)]
        assert row['changed'] == [np.flatnonzero(z.reshape(len(z), -1).any(axis=1)).tolist()
                                  for z in delta]
        for j in points[key]:
            selected, = [v[0] for a, b, _, v in row['evidence'] if a == b == j]
            y, x = divmod(selected, 16)
            counts = [int(z[j].sum()) for z in delta]
            tiles = delta[-1][j].reshape(3, 9, 8, 16, 8).sum(axis=(0, 2, 4))
            assert int(tiles.sum()) == counts[-1]
            center = int(tiles[y, x])
            vicinity = int(tiles[max(0, y-1):y+2, max(0, x-1):x+2].sum())
            yield [*key, j, *counts, selected, center, vicinity]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', nargs='?', type=Path, default=HERE/'patch-motion.json')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    print('scene edit crf index decoded grid32 grid128 tile inside surrounding3x3')
    for row in coverage(json.loads(args.report.read_text())):
        print(*row)


if __name__ == '__main__':
    main()
