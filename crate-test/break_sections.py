# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check scene evidence around a generated insert, replacement and shared shot."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np


def check(root, args):
    from scene_inputs import _render
    from test_scene_overview import check_filter, cli, encode

    shots = {k: _render(k) for k in 'ABCXY'}
    # Keep the two different inserts the same length, with no change in lag.
    shots['Y'] = shots['Y'][:len(shots['X'])]
    interval = [[len(shots['A']), len(shots['A']) + len(shots['X'])]]
    assert interval == [[36, 54]]
    for name, left, right in [('insert', 'ABC', 'AXBC'),
                              ('replace', 'AXBC', 'AYBC'),
                              ('same', 'AXBC', 'AXBC')]:
        paths = [root / (name + suffix + '.mkv') for suffix in ('a', 'b')]
        ids = []
        for path, sequence, q in zip(paths, (left, right), (22, 24), strict=True):
            encode(path, np.concatenate([shots[k] for k in sequence]), q)
            ids.append([(k, i) for k in sequence for i in range(len(shots[k]))])
        a, b = ids
        expected = {(i, b.index(key)) for i, key in enumerate(a) if key in b}
        extra = [[], interval] if name == 'insert' else [[], []]
        unlinked = [interval, interval] if name == 'replace' else extra
        for reverse in (False, True):
            files = paths[::-1] if reverse else paths
            report = cli(args.cli, files)
            check_filter(args.ff, files, report)
            pairs = [(j, i) if reverse else (i, j) for i, j, _ in report['pairs']]
            assert pairs == sorted(expected), (name, reverse)
            for index, side in enumerate(('left', 'right')):
                lane = report['scenes'][side]
                source = 1 - index if reverse else index
                gaps = [[s['start'], s['end']] for s in lane['shots'] if s['peer'] is None]
                assert lane['extra_ranges'] == extra[source], (name, side, lane)
                assert gaps == unlinked[source], (name, side, gaps)
        print(name, len(expected), 'shared frames, both orders. Extra', extra, 'unlinked', unlinked)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda path: Path(path).resolve(strict=True))
    if not __debug__:
        parser.error('Enable assertions')
    args = parser.parse_args()
    sys.path.insert(0, str(args.research_filter))
    with TemporaryDirectory() as tmp:
        check(Path(tmp), args)
