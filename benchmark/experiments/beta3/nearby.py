# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test a local context rule with known timing. Only run the matcher on proposed overrides."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from follower_stress import FOLLOWERS, encode, ensure, execute, lines, m, measure, reference
from fresh_neighbors import reference as later_reference
from joint_probes import delta, positions

SAVED = HERE / 'nearby-v48.jsonl'


def cases():
    # Replay the single-picture edits at all four initial proposals, even if
    # a future change would no longer propose these positions.
    pilot = ((36, 26, 55), (24, 27, 35), (28, 26, None), (64, 28, None),
             (16, 24, None), (19, 25, None), (20, 26, None), (21, 27, 55),
             (23, 28, None), (25, 29, None), (32, 23, None), (48, 24, None), (60, 30, 90))
    for gop, crf, target in pilot:
        spec = (gop, crf, 0)
        yield 'pilot', 'mobile', spec, [], 0
        if target:
            yield 'pilot', 'mobile', spec, [target], 1
        yield 'pilot', 'mobile', spec, FOLLOWERS, 1
    for source in ('mobile', 'mobile-new', 'crew', 'foreman'):
        for spec in ((24, 26, 0), (30, 28, 0), (36, 25, 2), (40, 26, 0), (50, 30, 3), (60, 29, 0)):
            for weight, ids in ((1, FOLLOWERS[::2]), (1, FOLLOWERS[1::2]), (1, FOLLOWERS),
                                (3, FOLLOWERS), (6, FOLLOWERS)):
                yield 'mixed', source, spec, ids, weight
    for gop, crf in ((20, 27), (21, 26), (23, 27), (24, 28), (25, 27), (26, 26), (27, 26),
                     (28, 27), (30, 26), (32, 26), (34, 26), (36, 27), (37, 26), (38, 26),
                     (39, 26), (40, 26), (48, 26), (50, 26), (52, 26), (64, 26)):
        for i in (25, 35, 55, 70, 90, 95):
            yield 'isolated', 'mobile', (gop, crf, 0), [i], 1


def propose(signal):
    z = np.asarray(signal)
    ids = np.asarray(FOLLOWERS)
    ensure(z.shape == (len(ids), 3) and np.isfinite(z).all(), 'Invalid diagnostic')
    picks = []
    for i, k in enumerate(ids):
        if z[i, 0] < -1 and max(z[i, 1:]) < -0.005:
            other = z[(abs(ids-k) <= 40) & (ids != k), 0]
            if len(other) >= 7 and other.mean() <= 0 and np.median(other) <= 0:
                picks.append(int(k))
    return picks


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    tools = [(args.build/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    digests = [m.sha(p) for p in tools]
    previous = None
    with args.out.open('x') as output:
        for group, source, spec, reverse, weight in cases():
            m.room(root, floor)
            if source != previous:
                if source == 'mobile-new':
                    ref = later_reference('mobile', args.cache, root, floor)
                else:
                    ref = reference(source, args.cache, root, floor)
                previous = source
            with TemporaryDirectory(dir=root) as d:
                tmp = Path(d)
                files, raw, truth = encode(tmp, ref, spec, reverse, weight)
                signal = measure(raw)
                picks = propose(signal)
                result = execute(tools, files, raw, tmp, truth) if picks else None
                row = dict(group=group, source=source, spec=spec, reverse=reverse, weight=weight,
                           signal=signal, proposals=picks, result=result,
                           decoded=[sha256(b''.join(deck)).hexdigest() for deck in raw])
                print(json.dumps(row, separators=(',', ':')), file=output, flush=True)
    ensure(digests == [m.sha(p) for p in tools], 'Build changed')


def verify(rows):
    out = {}
    for row, recipe in zip(rows, cases(), strict=True):
        group, source, spec, reverse, weight = recipe
        ensure((row['group'], row['source'], tuple(row['spec']), row['reverse'], row['weight'])
               == recipe, 'Changed recipe')
        proposals = propose(row['signal'])
        result = row['result']
        ensure(proposals == row['proposals'] and bool(proposals) == (result is not None),
               'Missing check or changed proposal')
        counts = out.setdefault(group, Counter())
        ids = set(proposals)
        counts.update(cases=1, checked=int(bool(ids)), proposals=len(ids), mixed=len(ids & set(reverse)))
        if ids:
            delta(result, result, [i-1 for i in FOLLOWERS] + reverse)
            hits = ids & positions(result['removed'])
            counts.update(clean=len(hits-set(reverse)), false=len(hits & set(reverse)))
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'build', 'cache', 'check'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.build and not args.check and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    elif args.build or args.cache:
        p.error('--out is required to run the matcher')
    rows = lines(args.out or args.check or SAVED)
    for name, counts in verify(rows).items():
        print(name, dict(counts))
    if SAVED.exists() and (args.out or args.check):
        ensure(rows == lines(SAVED), 'Changed results')
