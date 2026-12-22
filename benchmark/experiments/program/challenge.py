# SPDX-License-Identifier: LGPL-2.1-or-later
"""Independent transport controls for program recovery through lower thirds."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.ticker import run as test
from media import ensure, room
from transport import audit, encode

# Disjoint from the two development windows per title. Intervals are half-open.
WINDOW = {'crew': 132, 'akiyo': 24}
CUTS = {'short': [(11, 14)], 'late': [(31, 38)], 'none': [],
        'two': [(9, 12), (30, 34)]}
DEFAULT = [(16, 20)]
SWEEP = {f'sweep{dose}{step:+d}': (dose, step) for dose in (4,8,12) for step in (1,-1)}
BLIND = {f'stagger{dose}{step:+d}': (dose, step) for dose in (4,8) for step in (1,-1)}
CASES = [*CUTS, 'repeat', 'shift', 'patch', 'other-window', 'other-title',
         'mix4', 'mix12', 'across', 'donor', 'raised']


# Bus exposed weak blends in the first trial. Reserve a disjoint window for stagger.
START = {**WINDOW, 'bus': 82}
STAGGER_START = {'bus': 24, 'crew': 240, 'akiyo': 240}


def inputs(tmp, srcs, title, scenario):
    cuts = [(26,32)] if scenario in BLIND else CUTS.get(scenario, DEFAULT)
    paths = [tmp/'long.ts', tmp/'short.ts']
    streams = []
    ids = []
    case = ('ntsc_crop', 480, 704, 704, '4:3')
    for k in (0, 1):
        name = ('crew' if title == 'akiyo' else 'akiyo') if k and scenario == 'other-title' else title
        start = STAGGER_START[name] if scenario in BLIND else START[name]
        if k and scenario == 'other-window':
            start = 0 if title == 'bus' else 240
        if k and scenario == 'shift':
            start += 3
        header, frames = test.pictures(test.window(srcs[name], tmp/f'w{k}.y4m', start))
        ensure(len({f[:220*352] for f in frames}) == 48, 'Nonunique source')
        raw = tmp/f's{k}.y4m'
        order = []
        with raw.open('xb') as f:
            f.write(header)
            for t in range(48):
                pos = t-20 if scenario == 'repeat' and 30 <= t < 36 else t
                frame = frames[pos]
                identity = (name, pos + start)
                drop = k and any(a <= t < b for a,b in cuts)
                if k:
                    if scenario == 'patch' and t in (8, 25, 39):
                        buf = bytearray(frame)
                        plane = np.frombuffer(buf, np.uint8, 176*144, 352*288).reshape(144, 176)
                        plane[44:58, 26:40] ^= 128
                        frame = bytes(buf)
                        identity = None
                    rule = {'mix4': (25, 26, 4), 'mix12': (10, 9, 12),
                            'across': (15, 20, 8), 'donor': (20, 19, 8)}.get(scenario)
                    if scenario in SWEEP and t in (5,10,14,22,26,30,34,38,42):
                        dose, step = SWEEP[scenario]
                        rule = t,t+step,dose
                    if scenario in BLIND and t in (4,9,13,19,23,35,39,44):
                        dose, step = BLIND[scenario]
                        rule = t,t+step,dose
                    if rule and t == rule[0]:
                        x,y = [np.frombuffer(z, np.uint8).astype(np.int32)
                               for z in (frame, frames[rule[1]])]
                        frame = (((100-rule[2])*x+rule[2]*y+50)//100).astype(np.uint8).tobytes()
                        ensure(frame != frames[pos], 'Blend vanished')
                        identity = None
                if scenario == 'raised':
                    buf = bytearray(frame)
                    y = np.frombuffer(buf, np.uint8, 352*288).reshape(288,352)
                    y[222:246] = test.stripe(len(order), bool(k), 24)
                    frame = bytes(buf)
                else:
                    # A new phase, ticker B follows the shorter file's clock.
                    phase = len(order) + (9 if k else 3)
                    if k and phase >= test.ts.START:
                        phase += test.ts.STOP - test.ts.START
                    frame = test.stamp(frame, phase,
                                       'different' if k else 'shared', k)
                f.write(b'FRAME\n'+frame)
                if not drop:
                    order.append(identity)
        ids.append(order)
        streams.append(encode(raw, paths[k], case, bool(k), cuts=cuts if k else []))
        ensure(streams[-1]['frames']==len(order), 'Wrong map length')
    a,b = ids
    # Exclude both copies of repeated background content. Text never resolves identity.
    truth = {(a.index(z),j) for j,z in enumerate(b)
             if z is not None and a.count(z)==1 and b.count(z)==1}
    return paths, streams, truth


def measure(tmp, build, paths, streams, truth):
    maps, added = [], []
    for order in (1,-1):
        capture = {}
        with TemporaryDirectory(dir=tmp) as td:
            check = audit(*build, True, paths[::order], streams[::order],
                          {p[::order] for p in truth}, Path(td), capture=capture)
        ensure(capture and not any(check['issues'].values()), 'Interface difference')
        maps.append({(i,j)[::order] for i,j,_ in capture['pairs']})
        added.append({(i,j)[::order] for i,j in capture['regional'].get('ticker_added', [])})
    ensure(maps[0]==maps[1] and added[0]==added[1] and added[0]<=maps[0], 'Order difference')
    return maps[0], added[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build', nargs=2, type=Path, required=True)
    ap.add_argument('--cache', type=Path, required=True)
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--group', choices=['controls','sweep','stagger','bus','bus-stagger'], default='controls')
    args = ap.parse_args()
    ensure(args.floor_gib>=0 and not args.out.exists(), 'Check output and disk floor')
    build = [p.resolve(strict=True) for p in args.build]
    rows = []
    floor = args.floor_gib*2**30
    with TemporaryDirectory() as td:
        root = Path(td).resolve()
        titles = ('bus',) if args.group.startswith('bus') else tuple(WINDOW)
        needed = ('bus', 'akiyo') if args.group == 'bus' else titles
        srcs = {k:test.m.source(test.bench.BY_ID[k], args.cache, root, True, floor).resolve()
                for k in needed}
        for scenario in {'controls':CASES,'sweep':SWEEP,'stagger':BLIND,'bus':[*CASES, *SWEEP],
                         'bus-stagger':BLIND}[args.group]:
            for title in titles:
                room(root, floor)
                with TemporaryDirectory(dir=root) as folder:
                    tmp = Path(folder)
                    paths, streams, truth = inputs(tmp, srcs, title, scenario)
                    pairs, added = measure(tmp, build, paths, streams, truth)
                row = dict(name=title+'.'+scenario, streams=[s['sha256'] for s in streams],
                           truth=sorted(truth), pairs=sorted(pairs), program=sorted(added),
                           wrong=sorted(pairs-truth))
                print(row['name'], len(truth), len(pairs & truth), len(added), row['wrong'], flush=True)
                rows.append(row)
    test.bench.put(args.out, dict(scope='CLI and FFmpeg in both orders', cases=rows))


if __name__ == '__main__':
    main()
