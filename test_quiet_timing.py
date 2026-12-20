"""Measure timing evidence from short trajectories. No direct matches are made."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from quiet_scenes import CRFS, cases
from test_local_patch import decode
from test_paired_zoom import encode


def normalized(frames):
    """Flatten within-window deviations from each pixel's own mean."""
    series = np.lib.stride_tricks.sliding_window_view(frames, 13, axis=0)
    delta = series - series.mean(axis=2, keepdims=True)
    return delta.reshape(len(series), -1)


def centers(a, b):
    # Work in a common 13-picture window. Suppress the stationary background.
    x = normalized(a.astype(np.float64))
    y = normalized(b.astype(np.float64))
    power = (x*x).sum(1)[:, None] + (y*y).sum(1)[None, :]
    sim = 2*(x @ y.T)/np.maximum(power, 1)
    best_y, best_x = sim.argmax(1), sim.argmax(0)
    competitors_y = np.partition(sim, -2, axis=1)[:, -2]
    competitors_x = np.partition(sim, -2, axis=0)[-2]
    ca, cb = (Counter(t.tobytes() for t in stream) for stream in (a, b))
    out = set()
    for i, j in enumerate(best_y):
        if i != best_x[j] or sim[i, j] < .80:
            continue
        if sim[i, j] - max(competitors_y[i], competitors_x[j]) < .012:
            continue
        if ca[a[i+6].tobytes()] == cb[b[j+6].tobytes()] == 1:
            out.add((i+6, int(j)+6))
    return out


def compare(name, case, a, b, crf, truth, ids, size):
    hits = centers(a, b)
    assert hits == {(j, i) for i, j in centers(b, a)}
    # Each mixture in quiet_scenes replaces a frame at its original index.
    # A repeated ID cannot establish an unambiguous time correspondence.
    at_blend = {(i, j) for i, j in hits if ids[j] is None and i == j}
    return dict(scene=name, case=case, crf=crf, size=size, eligible=len(truth),
                distinct=len(set(t.tobytes() for t in b)),
                aligned=len(hits & truth), aligned_blend=len(at_blend),
                wrong_or_ambiguous=len(hits-truth-at_blend),
                centers=sorted(hits))


def run(folder):
    for scene, case, lhs, rhs, truth, ids in cases():
        ref = folder/f'{scene}-{case}.mkv'
        encode(ref, lhs)
        a = decode(ref, len(lhs))
        for crf in CRFS:
            dst = folder/f'{scene}-{case}-{crf}.mkv'
            encode(dst, rhs, crf)
            b = decode(dst, len(rhs))
            for size in a:
                yield compare(scene, case, a[size], b[size], crf, truth, ids, size)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    target = parser.parse_args().output
    if target.exists():
        parser.error('Choose a new filename')
    with TemporaryDirectory() as folder:
        rows = list(run(Path(folder)))
    assert len(rows) == 120
    totals = {}
    for size in ('32x32', '128x72'):
        subset = [r for r in rows if r['size'] == size]
        totals[size] = {key: sum(r[key] for r in subset)
                        for key in ('eligible', 'aligned', 'aligned_blend', 'wrong_or_ambiguous')}
    print(totals)
    with target.open('x') as f:
        json.dump(dict(rule_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                       totals=totals, rows=rows), f, indent=2)
        f.write('\n')
