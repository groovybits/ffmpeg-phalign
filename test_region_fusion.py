"""Does combining full-frame and regional fingerprints or color differences help?"""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import subprocess

import numpy as np

from test_regions import HERE, inputs, labels, trial, variants

MODES = ('whole64', 'whole256', 'halves', 'quarters', 'broadcast', 'motion',
         'cascade', 'phase', 'anchored', 'sum_quarters', 'sum_broadcast', 'sum_motion',
         'small_motion', 'global_y', 'global_yuv', 'local_y', 'local_yuv',
         'joint_y', 'joint_yuv', 'sum_halves')


def color_clock():
    """Adjacent source ticks have identical Y but different Cb and Cr."""
    y, x = np.indices((144, 256))
    v, u = y[::2, ::2]//2, x[::2, ::2]//2
    field = np.random.default_rng(1239).integers(0, 137, size=(18, 32))
    frames = []
    for t in range(128):
        k = t//2
        lum = 49+field[(y+k)//8 % 18, (x+2*k)//8 % 32]
        lum[y >= 104] = 120
        mark = (v >= 52) & ((u-3*t) % 128 < 11)
        cb = np.where(mark, 202, 98)
        cr = np.where(mark, 55, 178)
        frames.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    src = np.asarray(frames, dtype='u1')
    assert np.array_equal(src[::2, :256*144], src[1::2, :256*144])
    assert len(set(map(bytes, src))) == 128
    return src


def extra():
    src = color_clock()
    lookup = {bytes(p): i for i, p in enumerate(src)}
    for case, target, ids in variants(src):
        assert [lookup.get(bytes(p)) for p in target] == ids
        for crf in (28, 39):
            yield 'color_clock', case, crf, src[::2], target, list(range(0, 128, 2)), ids
    for crf in (28, 39):
        yield 'color_clock', 'twins', crf, src, src, list(range(128)), list(range(128))


def combined(binary, a, b):
    data = struct.pack('<HH', len(a), len(b)) + b''.join(a+b)
    line = subprocess.check_output([binary, '--combine'], input=data, timeout=30).decode()
    return [json.loads(x.replace('(', '[').replace(')', ']')) for x in line.split('|')]


def methods(votes):
    results = {k: {(i, j) for i, j, mask in votes if mask & (1 << n)}
               for n, k in enumerate(MODES)}
    for key in ('motion', 'halves', 'quarters', 'broadcast', 'anchored'):
        results['agree_'+key] = results['whole256'] & results[key]
    for key in ('sum_motion', 'anchored'):
        for color in ('joint_y', 'joint_yuv'):
            results[key+'_'+color] = results[key] & results[color]
    for key in ('global_y', 'global_yuv', 'local_yuv', 'joint_yuv'):
        selected = results[key]
        results[key+'_run'] = {(i, j) for i, j in selected
                               if (i-1, j-1) in selected and (i+1, j+1) in selected}
    return results


def tally(rows):
    total = Counter()
    for r in rows:
        good, copies = labels(r['left'], r['right'])
        base = set(map(tuple, r['shared']))
        total.update(trials=1, eligible=len(good), missed=len(good-base))
        for name, pairs in dict(shared=base, **methods(r['votes'])).items():
            if name != 'shared':
                assert not pairs & base
            total[name+'_correct'] += len(pairs & good)
            total[name+'_wrong'] += len(pairs-good-copies)
            total[name+'_repeat'] += len(pairs & copies)
    return dict(sorted(total.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe', 'output'):
        parser.add_argument(key, type=lambda v: Path(v).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output file')
    previous = json.loads((HERE/'regions.json').read_text())['rows']
    rows = []
    for item, old in zip(inputs(), previous, strict=True):
        r = trial(args, *item, runner=combined)
        assert all(r[k] == old[k] for k in old if k != 'votes')
        assert [[i, j, mask & 511] for i, j, mask in r['votes'] if mask & 511] == old['votes']
        rows.append(r)
    assert len(rows) == 102
    rows.extend(trial(args, *v, runner=combined) for v in extra())
    assert len(rows) == 118
    totals = dict(previous=tally(rows[:102]), color=tally(rows[102:]))
    with args.output.open('x') as f:
        json.dump(dict(totals=totals, rows=rows), f, separators=(',', ':'))
        f.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
