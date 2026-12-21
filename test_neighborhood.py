"""Inspect fixed positions with and without fine sampling, independent of acceptance."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_cut_boundary import encode
from test_gap_trace import fresh
from test_patch_motion import fine, samples
from test_replays import run


def measure(binary, a, b):
    def observe(x, y):
        data = b''.join(v[k-1:k+2].tobytes() for k in range(18, 43) for v in (x, y))
        output = run([binary, str(x.shape[-1])], data).stdout
        return [list(map(int, line.split())) for line in output.splitlines()]

    values = observe(a, b)
    assert len(values) == 25 and values == observe(b, a)
    return values


def extract(frames, q):
    with TemporaryDirectory() as folder:
        path = Path(folder)/'input.mkv'
        small, _ = encode(path, frames, q, Fraction(30000, 1001))
        return np.frombuffer(b''.join(small), 'u1').reshape(-1, 3, 32, 32), fine(path)


def generate(binary):
    cache = {}
    for scene, case, q, a, b, left, right in (*samples(), *fresh()):
        if scene == 'cuts' or any(y is not None and x != y for x, y in zip(left, right)):
            continue
        assert len(left) == len(right)
        key = scene, bool(q)
        if key not in cache:
            cache[key] = extract(a, 22 if q else 0)
        grids = zip(cache[key], extract(b, q), strict=True)
        low, high = [measure(binary, u, v) for u, v in grids]
        yield [scene, case, q, [[i, int(left[i] == right[i]), small, large]
                                for i, small, large in zip(range(18, 43), low, high, strict=True)]]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('probe', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a new output file')
    rows = list(generate(args.probe.resolve()))
    assert len(rows) == 28
    with args.output.open('x') as stream:
        for row in rows:
            print(json.dumps(row), file=stream)
