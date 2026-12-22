# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change a decoded prefix and audit a distant clean target in a byte-identical suffix."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from isolated_donors import (FORWARD, baselines, decode, elementary, ensure, execute,
                             lines, m, positions, recipes, reference)

SAVED = HERE/'suffix.jsonl'
TRIAL = 124
TARGET = 105
ENDS = (0, 5, 19, *range(20, 40))
COUNTERFACTUALS = {'only-36': (36,), '5-and-36': (5, 36), 'all-except-36': (*range(5, 36), 37, 38, 39)}


def generate(args, variants=None):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    tools = [(args.build/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    digests = list(map(m.sha, tools))
    item, digest = list(recipes())[TRIAL]
    ensure(item['spec'] == [40, 25, 0] and item['target'] == 5 and item['offset'] == -1,
           'Trial changed')
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    b = list(a)
    for j in FORWARD:
        b[j] = m.mix(a[j], a[j+1], 12)
    old = decode(elementary(b, item['spec']))
    b[5] = m.mix(a[5], a[4], 1)
    new = decode(elementary(b, item['spec']))
    ensure(sha256(old).hexdigest() == item['decoded'][1] and sha256(new).hexdigest() == digest,
           'Different endpoint encodes')
    ensure(np.flatnonzero((old != new).any(axis=1)).tolist() == list(range(5, 40)), 'Changed span')
    with args.out.open('x') as stream:
        for end in (variants or (*ENDS, *COUNTERFACTUALS)):
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as folder:
                tmp = Path(folder)
                files = [tmp/'a.mkv', tmp/'b.mkv']
                if end in COUNTERFACTUALS:
                    deck = old.copy()
                    for index in COUNTERFACTUALS[end]:
                        deck[index] = new[index]
                else:
                    deck = np.concatenate((new[:end+1], old[end+1:]))
                frames = m.chunks(deck.tobytes(), m.N)
                m.encode(a, m.CLOCK, files[0], 'identity')
                m.encode(frames, m.CLOCK, files[1], 'identity')
                decks = [m.decode(f, m.N) for f in files]
                ensure(decks == [a, frames], 'Lossless transfer failed')
                # These are hybrid decoded pictures. Use only coordinates and
                # vetoes, never whole-clip quality or accuracy from these maps.
                data = execute(tools, files, decks, tmp, [[i] for i in range(m.N)])
                row = dict(end=end, suffix=sha256(b''.join(frames[40:])).hexdigest(),
                           pairs=data['pairs'], removed=data['removed'])
                print(json.dumps(row, separators=(',', ':')), file=stream, flush=True)
    ensure(digests == list(map(m.sha, tools)), 'Build changed')


def verify(rows):
    base = baselines()[(40, 25, 0)]
    alternate = lines(HERE/'isolated-v48.jsonl')[TRIAL]['result']
    for saved, actual in ((base, rows[0]), (alternate, rows[len(ENDS)-1])):
        ensure(all(saved[k] == actual[k] for k in ('pairs', 'removed')), 'Endpoint changed')
    reviewed = positions(base['pairs']) | positions(base['removed'])
    state = None
    switches = []
    for end, row in zip((*ENDS, *COUNTERFACTUALS), rows, strict=True):
        keep, veto = positions(row['pairs']), positions(row['removed'])
        ensure(not keep & veto and TARGET in keep | veto and keep | veto == reviewed, 'No target decision')
        ensure(row['end'] == end and row['suffix'] == rows[0]['suffix'], 'Changed suffix')
        current = TARGET in keep
        if end in ENDS and state is not None and current != state:
            switches.append((end, current))
        state = current
    return switches, sum((positions(r['pairs']) | positions(r['removed'])) == reviewed for r in rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'cache', 'build'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.build and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    rows = lines(args.out or SAVED)
    print(verify(rows))
    if args.out and SAVED.exists():
        ensure(rows == lines(SAVED), 'Different maps')
