# SPDX-License-Identifier: LGPL-2.1-or-later
"""Remove adjacent residuals separately and vary the actual edit before a clean frame."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import context_edges as context
from isolated_donors import FORWARD, limits, lines, m, recipes, reference, decode, elementary, ensure

SAVED = HERE/'side-residuals.jsonl'
PARTS = ('both', 'center', 'without_previous', 'without_next')


def project(pictures):
    a, b = pictures
    mean = (a+b)/2
    motion = mean[2]-mean[0]
    prior, center, following = b-a
    norm = (motion*motion).sum()
    ensure(norm > 0, 'Zero motion')
    diff = (center-(prior+following)/2, center, center-following/2, center-prior/2)
    return [round(float((motion*y).sum()/norm)*1_000_000) for y in diff]


def both_orders(data):
    x = data.astype(float)
    result = project(x)
    ensure(result == [-v for v in project(x[::-1])], 'Deck order changed the result')
    return result


def measure(a, b, i):
    pair = np.stack([deck[i-1:i+2] for deck in (a, b)])
    y = pair[:, :, :256*144].reshape(2, 3, 72, 2, 128, 2).mean((3, 5))
    uv = pair[:, :, 256*144:].reshape(2, 3, 144, 128)
    return dict(y=both_orders(y), uv=both_orders(uv))


def selected():
    groups = {}
    for target in limits.targets():
        groups.setdefault(tuple(target['spec']), []).append(target['target'])
    return groups


def plans():
    for spec, ids in selected().items():
        for name in ('all', 'none'):
            yield spec, name, ids, FORWARD if name == 'all' else []
        for i in ids:
            yield spec, 'alone', [i], [i-1]
            yield spec, 'skip', [i], [n for n in FORWARD if n != i-1]


def pixels(a):
    return np.frombuffer(b''.join(a), np.uint8).reshape(m.N, m.SIZE)


def assemble(a, edits):
    b = list(a)
    for k in edits:
        b[k] = m.mix(a[k], a[k+1], 12)
        ensure(b[k] != a[k], 'Invisible edit')
    return b


def generate(root, cache, ffmpeg, floor):
    frames = reference('mobile', cache, root, floor)
    a = pixels(frames)
    for spec, name, ids, edits in plans():
        m.room(root, floor)
        b = decode(elementary(assemble(frames, edits), spec))
        digest = sha256(b).hexdigest()
        for i in ids:
            ensure(i not in edits, 'Edited control')
            yield dict(spec=spec, trial=name, i=i, decoded=digest, **measure(a, b, i))
    original = assemble(frames, FORWARD)
    for item, digest in recipes():
        m.room(root, floor)
        spec, i, k = item['spec'], item['target'], item['offset']
        variant = original.copy()
        variant[i] = m.mix(frames[i], frames[i+k], 1)
        b = decode(elementary(variant, spec))
        ensure(sha256(b).hexdigest() == digest, 'One-percent delivery changed')
        yield dict(spec=spec, trial='edit', i=i, offset=k, decoded=digest, **measure(a, b, i))
    later = context.later('mobile', cache, root, floor)
    for row, i in context.interruptions():
        m.room(root, floor)
        original = assemble(later, FORWARD)
        if row['weight']:
            for j in FORWARD:
                original[j+1] = m.mix(later[j+1], later[j], row['weight'])
        b = decode(elementary(original, row['spec']))
        digest = sha256(b).hexdigest()
        ensure(digest == row['decoded'][1], 'Interruption changed')
        yield dict(spec=row['spec'], trial='gap', weight=row['weight'], i=i,
                   decoded=digest, **measure(pixels(later), b, i))

    # Reuse the hash-checked, crop-corrected luma windows for Crew A33/B28.
    # The controls have no common chroma grid in this fixture.
    def measurement(a, b):
        return both_orders(np.stack([y[1:4].reshape(3, 180, 2, 352, 2).mean((2, 4))
                                     for y in (a, b)]))

    with patch.object(context, 'compare', measurement):
        for row in context.crew(root, cache, ffmpeg, floor):
            yield dict(spec=row['spec'], trial='crew', bitstream=row['digest'], y=row['scores'])


def validate_measurement(row):
    for key in (('y',) if row['trial'] == 'crew' else ('y', 'uv')):
        values = row[key]
        ensure(len(values) == len(PARTS) and all(type(v) is int for v in values),
               'Invalid projections')
        both, center, leave_prior, leave_following = values
        ensure(abs(both+center-leave_prior-leave_following) <= 2, 'Residual identity failed')


def verify(rows):
    for row in rows:
        validate_measurement(row)
    it = iter(rows)
    targets = {(tuple(r['spec']), r['target']): r['decoded'][1] for r in limits.targets()}
    prior = {}
    grouped = {}
    for spec, name, ids, _ in plans():
        digest = None
        for i in ids:
            row = next(it)
            ensure((tuple(row['spec']), row['trial'], row['i']) == (spec, name, i), 'Wrong control')
            if digest is None:
                digest = row['decoded']
            ensure(row['decoded'] == digest and len(digest) == 64, 'Control mismatch')
            if name == 'all':
                ensure(digest == targets[spec, i], 'Reference delivery changed')
                prior[spec, i] = row
            grouped.setdefault(name, []).append(row)
    twins = {(tuple(r['spec']), r['target']) for r in lines(limits.SAVED) if r['identical']}
    responses = {}
    for item, digest in recipes():
        row = next(it)
        spec, i, k = tuple(item['spec']), item['target'], item['offset']
        ensure((tuple(row['spec']), row['trial'], row['i'], row['offset'], row['decoded']) ==
               (spec, 'edit', i, k, digest), 'Changed one-percent trial')
        for plane in ('y', 'uv'):
            change = np.subtract(row[plane], prior[spec, i][plane])
            for group in ('all', 'with alternative' if (spec, i) in twins else 'other'):
                count = responses.setdefault((plane, group), Counter())
                count.update(cases=1)
                for part, move in zip(PARTS, change, strict=True):
                    count[part] += int(k*move > 0)
    for previous, i in context.interruptions():
        row = next(it)
        ensure((row['spec'], row['trial'], row['weight'], row['i'], row['decoded']) ==
               (previous['spec'], 'gap', previous['weight'], i, previous['decoded'][1]), 'Wrong gap')
        grouped.setdefault('gap', []).append(row)
    crew = {}
    for spec in context.cases():
        row = next(it)
        ensure(row['trial'] == 'crew' and tuple(row['spec']) == spec
               and row['bitstream'] == context.control(spec)['bitstream'], 'Wrong Crew variant')
        crew[spec] = row['y']
    ensure(next(it, None) is None, 'Unexpected trial')
    crosses = {(name, plane): (np.array([r[plane] for r in records]) <= -30000).sum(0).tolist()
               for name, records in grouped.items() for plane in ('y', 'uv')}
    differences = {(early, gop): np.subtract(crew[early, True, gop],
                                           crew[early, False, gop]).tolist()
                   for early in (False, True) for gop in (10, 15, 20)}
    return crosses, responses, differences


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('cache', 'build', 'out'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.build and args.floor_gib >= 0, 'Missing inputs')
        root = args.out.resolve().parent
        floor = args.floor_gib * 2**30
        m.room(root, floor)
        with TemporaryDirectory(dir=root) as folder, args.out.open('x') as output:
            for row in generate(Path(folder), args.cache, (args.build/'ffmpeg').resolve(strict=True), floor):
                print(json.dumps(row, separators=(',', ':')), file=output, flush=True)
    rows = lines(args.out or SAVED)
    for group in verify(rows):
        for label, result in group.items():
            print(label, result)
    if args.out and SAVED.exists():
        ensure(rows == lines(SAVED), 'Measurement drift')
