"""Challenge timing estimates with signed motion checks. No matcher changes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from quiet_scenes import cases
from test_local_patch import decode
from test_paired_zoom import encode
from test_quiet_timing import centers


def stable(a, b, hints):
    """Require contiguous support plus small lag on two time scales."""
    def check(i, j):
        if not all((i+t, j+t) in hints for t in (-2, -1, 1, 2)):
            return False
        x, y = a[i-4:i+5].astype(np.float64), b[j-4:j+5].astype(np.float64)
        r = y[2:7]-x[2:7]
        r -= r.mean(1, keepdims=True)
        for radius in (1, 2):
            forward = (x+y)[2+radius:7+radius]
            backward = (x+y)[2-radius:7-radius]
            v = (forward-backward)/(4*radius)
            v -= v.mean(1, keepdims=True)
            power = (v*v).sum(1)
            if power.min() < 1:
                return False
            shift = (v*r).sum(1)/power
            if abs(shift[2]) > .06 or abs(np.median(shift)) > .04:
                return False
        return True
    return {(i, j) for i, j in hints if check(i, j)}


def run(folder, inputs):
    for scene, case, lhs, rhs, truth, ids in cases():
        source = [r for r in inputs if r['scene'] == scene and r['case'] == case]
        for row in source:
            hints = set(map(tuple, row['centers']))
            if not hints:
                continue
            size, crf = row['size'], row['crf']
            ref = folder/f'{scene}-{case}-{size}-{crf}-a.mkv'
            dst = folder/f'{scene}-{case}-{size}-{crf}-b.mkv'
            encode(ref, lhs)
            encode(dst, rhs, crf)
            a = decode(ref, len(lhs))[size]
            b = decode(dst, len(rhs))[size]
            assert hints == centers(a, b)
            kept = stable(a, b, hints)
            reverse = stable(b, a, {(j, i) for i, j in hints})
            assert kept == {(j, i) for i, j in reverse}
            errors = kept-truth
            yield dict(scene=scene, case=case, crf=crf, size=size, correct=len(kept & truth),
                       wrong=len(errors), blends=sum(ids[j] is None for i, j in errors),
                       proposals=sorted(kept), errors=sorted(errors))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('timing', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new filename')
    data = json.loads(args.timing.read_text())
    assert len(data['rows']) == 120
    with TemporaryDirectory() as folder:
        rows = list(run(Path(folder), data['rows']))
    assert len(rows) == sum(bool(r['centers']) for r in data['rows'])
    totals = {}
    for size, counts in data['totals'].items():
        totals[size] = dict(eligible=counts['eligible'])
        for key in ('correct', 'wrong', 'blends'):
            totals[size][key] = sum(r[key] for r in rows if r['size'] == size)
    print(totals)
    with args.output.open('x') as f:
        json.dump(dict(rule_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                       input_sha256=sha256(args.timing.read_bytes()).hexdigest(),
                       totals=totals, rows_with_hints=rows), f, indent=2)
        f.write('\n')
