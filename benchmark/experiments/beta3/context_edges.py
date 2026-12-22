# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test the same five-picture edge projections on Crew and the clean Mobile interruption."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from directional_edges import OFFSETS, measure
from isolated_donors import FORWARD, elementary, decode, ensure, lines, m, limits
from fresh_neighbors import reference as later
from exchange import fixture, PROFILES, encode

SAVED = HERE/'context-edges.jsonl'


def cases():
    for early in (False, True):
        for mixed in (False, True):
            for gop in (10, 15, 20):
                yield early, mixed, gop


def control(spec):
    early, mixed, gop = spec
    matches = [r for r in lines(limits.HERE/f'g{gop}.jsonl') if r['center_early'] == early
               and r['blend'] == mixed and r['context_early'] == early]
    ensure(len(matches) == 1, 'Changed Crew recipe')
    return matches[0]


def compare(a, b):
    window = np.stack([a, b])
    scores = measure(window)
    ensure(scores == measure(window[::-1]), 'Direction changed the result')
    return scores


def crew(root, cache, ff, floor):
    test = fixture.test
    src = m.source(test.bench.BY_ID['crew'], cache, root, True, floor).resolve()
    paths, _, gold, _ = test.assemble(root, {'crew': src}, ('crop', 'crew', 'crew', 'different'),
                                     {'crew': 48})
    ensure(all((i, i-5) in gold for i in range(31, 36)), 'Changed cut')
    # The original crop removed eight samples on either side. Compare the
    # upper 360 lines of the reference on the encoded picture's sample grid.
    x = (np.arange(704)+8.5)*704/720-.5
    left = np.floor(x).astype(int)
    ref = fixture.decode(ff, paths[0], 48)[31:36, :360]
    a = ref[:, :, left]*(1-(x-left)) + ref[:, :, left+1]*(x-left)
    for spec in cases():
        early, mixed, gop = spec
        indices = (11, 13, 15)*early + (33,)*mixed
        m.room(root, floor)
        with TemporaryDirectory(dir=root) as folder:
            tmp = Path(folder)
            holes = {p for p in gold if p[0] in indices}
            path = fixture.changed(tmp, src, 48, 'crew', 'crop', holes, 1)[0] if indices else paths[1]
            if gop != 15:
                profile = 'g'+str(gop)
                PROFILES[profile] = (gop, 2)
                raw = tmp/'variant.y4m' if indices else root/'stamped1.y4m'
                path = tmp/'delivery.ts'
                encode(path, raw, profile, [])
            old = control(spec)
            frames = fixture.decode(ff, path, 43)
            ensure(m.sha(path) == old['bitstream'] and
                   sha256(frames[28].tobytes()).hexdigest() == old['center'], 'Crew changed')
            yield dict(spec=spec, source='crew', digest=old['bitstream'],
                       scores=compare(a, frames[26:31, :360].astype(float)))


def interruptions():
    for row in lines(limits.HERE/'fresh-v48.jsonl'):
        if row['title'] == 'mobile' and row['weight'] is not None:
            for i, j in row['result']['removed']:
                if i in (64, 65):
                    ensure(i == j and j not in row['edited'], 'Wrong interruption')
                    yield row, i


def mobile(root, cache, floor):
    a = later('mobile', cache, root, floor)
    raw = np.frombuffer(b''.join(a), np.uint8).reshape(m.N, 216, 256)
    for row, i in interruptions():
        m.room(root, floor)
        trial = list(a)
        for j in FORWARD:
            trial[j] = m.mix(a[j], a[j+1], 12)
            if row['weight']:
                trial[j+1] = m.mix(a[j+1], a[j], row['weight'])
        b = decode(elementary(trial, row['spec'])).reshape(m.N, 216, 256)
        ensure(sha256(b).hexdigest() == row['decoded'][1], 'Mobile changed')
        yield dict(spec=[row['spec'][2], row['weight'], i], source='mobile',
                   digest=row['decoded'][1], scores=compare(raw[i-2:i+3, :144], b[i-2:i+3, :144]))


def verify(rows):
    ensure(len(rows) == 19, 'Incomplete context test')
    crew_rows = {}
    for row, spec in zip(rows[:12], cases(), strict=True):
        ensure(row['source'] == 'crew' and tuple(row['spec']) == spec and
               row['digest'] == control(spec)['bitstream'], 'Incorrect Crew trial')
        crew_rows[spec] = np.asarray(row['scores'])[OFFSETS.index(1)]
    for row, (r, i) in zip(rows[12:], interruptions(), strict=True):
        ensure(row['source'] == 'mobile' and row['spec'] == [r['spec'][2], r['weight'], i]
               and row['digest'] == r['decoded'][1], 'Wrong clean position')
    ensure(all(np.shape(row['scores']) == (4, 3, 2) and np.isfinite(row['scores']).all()
               for row in rows), 'Invalid projections')
    return {(early, gop): crew_rows[early, True, gop] - crew_rows[early, False, gop]
            for early in (False, True) for gop in (10, 15, 20)}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'build', 'cache'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.build and args.floor_gib >= 0, 'Missing inputs')
        floor = args.floor_gib * 2**30
        root = args.out.resolve().parent
        m.room(root, floor)
        with TemporaryDirectory(dir=root) as d, args.out.open('x') as output:
            deck = (args.build/'ffmpeg').resolve(strict=True)
            for generator in (crew(Path(d), args.cache, deck, floor), mobile(Path(d), args.cache, floor)):
                for row in generator:
                    print(json.dumps(row, separators=(',', ':')), file=output, flush=True)
    rows = lines(args.out or SAVED)
    for key, values in verify(rows).items():
        print(key, np.round(values*10000).astype(int).tolist())
    if args.out and SAVED.exists():
        ensure(rows == lines(SAVED), 'Changed projections')
