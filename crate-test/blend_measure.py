# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure raw five-picture neighborhoods without passing any truth to the probe."""
import argparse
import json
from pathlib import Path
import subprocess

from blend_cases import GROUPS, SIZE, read


def evaluate(tool, raw, pairs):
    def frames(i, j):
        return b''.join(s[(p-2)*SIZE:(p+3)*SIZE] for p, s in zip((i, j), raw, strict=True))
    out = []
    for start in range(0, len(pairs), 16):
        block = pairs[start:start+16]
        stream = b''.join(frames(i, j) for i, j in block)
        assert len(stream) == 10*SIZE*len(block)
        rows = subprocess.run([tool], input=stream, capture_output=True,
                              check=True, timeout=120).stdout.splitlines()
        assert len(rows) == len(block)
        for row in rows:
            values = list(map(float, row.split()))
            assert len(values) == 165
            out.append(values)
    return out


def swap(v):
    # Reversal exchanges two groups of echo measurements and negates
    # the directional fields of the three local fits and the pooled fit.
    odd = {p+d for p in (9, 16, 23, 30) for d in (1, 2, 3, 4)}
    ordered = v[:61]+v[101:141]+v[61:101]+v[141:]
    return [-x if k in odd else x for k, x in enumerate(ordered)]


def measure(tool, row, raw):
    left, right = row['sizes']
    positions = [(i, j) for lane in ('extra', 'rust') for i, j, _ in row['pairs'][lane]
                 if 2 <= i < left-2 and 2 <= j < right-2]
    assert len(positions) == len(set(positions))
    fwd = evaluate(tool, raw, positions)
    rev = evaluate(tool, raw[::-1], [(j, i) for i, j in positions])
    for f, r in zip(fwd, rev, strict=True):
        assert swap(r) == f
    return dict(row, observations=[[i, j, v] for (i, j), v in zip(positions, fwd, strict=True)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('probe', type=Path)
    parser.add_argument('cache', type=Path)
    parser.add_argument('group', choices=GROUPS)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    for sample, data in read(args.cache/args.group):
        print(json.dumps(measure(args.probe.resolve(strict=True), sample, data)), flush=True)
