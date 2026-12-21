# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare the Rust repeat scan to a direct batch calculation on raw generated clips."""
import argparse
from pathlib import Path
import subprocess
import sys

import numpy as np

import repeat_holdout
import repeat_detail_inputs
import repeat_followup
import repeat_inputs


def oracle(pixels, relaxed):
    n = len(pixels)
    luma = pixels[:, :256*144].reshape(n, 36, 4, 64, 4)
    chroma = pixels[:, 256*144:].reshape(n, 2, 36, 2, 64, 2)
    y = ((luma.sum((2, 4)).astype(np.int32)+8)//16).reshape(n, -1)
    uv = ((chroma.sum((3, 5)).astype(np.int32)+2)//4).reshape(n, -1)
    out = []
    for lag in range(6, min(97, n-5)):
        difference = abs(y[lag:]-y[:-lag])
        err = difference.max(1)
        if relaxed:
            err[(err > 64) & ((difference > 64).sum(1) <= 4)] = 64
        diff = abs(uv[lag:]-uv[:-lag]).max(1)
        for i in range(n-lag-5):
            d = err[i:i+6]
            if max(d) > 64 or max(diff[i:i+6]) > 32:
                continue
            a = np.diff(y[i:i+6], axis=0)
            b = np.diff(y[lag+i:lag+i+6], axis=0)
            steps = np.minimum(abs(a).max(1), abs(b).max(1))
            if (steps >= 16).sum() < 3:
                continue
            peak = max(d) <= 36 and (steps**2).sum() > 2*(d**2).sum()
            coherent = 8*(a*b).sum() >= 3*(a*a+b*b).sum()
            if peak or coherent:
                out.append((lag+i+5, lag, int(peak)+2*int(coherent)))
    return sorted(out)


def examples():
    twin = None
    for group in (repeat_inputs, repeat_holdout, repeat_detail_inputs, repeat_followup):
        for i, row in enumerate(group.fresh()):
            if i % 2:
                continue  # Same source at another encoder setting.
            name, _, a, b, path, x, y, *_ = row
            if name == 'omit_first':
                twin = a, b, x, y, path
            if name == 'omit_second':
                assert path != twin[-1]
                assert all(np.array_equal(first, second)
                           for first, second in zip(twin[:-1], (a, b, x, y), strict=True))
            yield b
    rng = np.random.default_rng(2791)
    for lag in (6, 7, 64, 65, 95, 96, 97):
        src = rng.integers(20, 200, (lag+6, 256*216), dtype=np.uint8)
        src[lag:] = src[:6]
        yield src
        src[lag:, :256*144] += 47
        yield src


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('research_filter', type=Path)
    parser.add_argument('probe', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter.resolve(strict=True)))
    total = 0
    for n, pixels in enumerate(examples(), 1):
        for mode in ([], ['--detail-peers']):
            lines = subprocess.run([args.probe.resolve(strict=True), *mode], input=pixels.tobytes(),
                                   capture_output=True, timeout=30, check=True).stdout.splitlines()
            predicted = [tuple(map(int, line.split())) for line in lines]
            assert predicted == oracle(pixels, bool(mode))
            total += len(predicted)
    print(n*2, 'checks passed with', total, 'matching repeat records')
