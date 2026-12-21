# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paired checks of original and normalized pictures. No private media."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

BENCH = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BENCH))
from experiments.quiet import check
import bench
import compare
import media as m
import score


def echoes(ref, gap, weight, between=0, shift=0):
    frames, truth = [], []
    for i in range(max(shift, 0), len(ref)+min(shift, 0)):
        dose = 0 if i < 10 or i+1 == len(ref) else weight if (i-10) % gap == 0 else between
        frames.append(m.mix(ref[i], ref[i+1], dose) if dose else ref[i])
        truth.append([i, i+1] if dose else [i])
    return frames, truth


def fixtures(ref, source):
    # A second set added after the recurring-mixture tests missed two
    # isolated exposures. These are development cases from here on.
    for label, vf in (
        ('subtle', 'eq=contrast=0.91:brightness=0.071:saturation=1.13'),
        ('bar', 'drawbox=x=0:y=116:w=iw:h=28:color=black:t=fill'),
        ('aperture', 'crop=248:144:4:0,scale=256:144'),
    ):
        for kind in ('sparse', 'broken'):
            ids = list(range(m.N))
            if kind == 'broken':
                ids[27:41] = [26]*14
                ids[59:66] = list(range(50,57))
                ids[90:100] = list(range(91,101))
            raw, lineage = [ref[i] for i in ids], [[i] for i in ids]
            if kind == 'sparse':
                for i, weight, step in [(21,12,-1), (47,25,1), (58,12,1), (90,16,-1)]:
                    raw[i] = m.mix(ref[i], ref[i+step], weight)
                    lineage[i] = [i,i+step]
            yield label+'-'+kind, m.filter_raw(raw,vf,len(raw)), lineage
    if source == 'mobile':
        return
    if source == 'moving':
        for gap, weight, rest, skip in (
            (4, 12, 0, 0), (4, 12, 0, 3), (4, 12, 0, -3), (3, 12, 0, 0), (5, 12, 0, 0),
            (4, 15, 0, 0), (4, 20, 0, 0), (4, 10, 0, 0), (4, 8, 0, 0), (4, 0, 0, 0),
            (4, 12, 4, 0), (4, 12, 7, 0), (4, 12, 9, 0), (4, 12, 11, 0),
        ):
            yield f'echo-{gap}-{weight}-{rest}-{skip}', *echoes(ref, gap, weight, rest, skip)
    for recipe in ('identity', 'echo12', 'echo7', 'echo4', 'drop_one', 'replay', 'blackout'):
        if recipe.startswith('echo'):
            src, truth = echoes(ref, 4, int(recipe[4:]))
        else:
            src, truth, *_ = m.progressive(ref, recipe)
        for label, vf in (
            ('lift', 'eq=brightness=0.085:contrast=0.82:saturation=0.81'),
            ('caption', 'drawbox=x=0:y=0:w=iw:h=20:color=gray:t=fill,'
                        'drawbox=x=12:y=120:w=44:h=14:color=0x55ffee:t=fill'),
            ('crop', 'crop=244:144:6:0,scale=256:144'),
        ):
            yield f'{recipe}-{label}', m.filter_raw(src, vf, len(src)), truth


def run(root, name, ref, data, truth, builds):
    with TemporaryDirectory(dir=root) as td:
        tmp = Path(td)
        paths = [tmp/'a.mkv', tmp/'b.mkv']
        m.encode(ref, m.CLOCK, paths[0], 'identity')
        m.encode(data, m.CLOCK, paths[1], 'avc')
        raw = [m.decode(p, n) for p, n in zip(paths, (len(ref), len(data)))]
        m.ensure(raw[0] == ref, 'Reference changed')
        maps = []
        for cli, ff in builds:
            forward, reverse = [compare.run(cli, ff, 'regional', paths[::step], raw[::step], tmp)
                                for step in (1, -1)]
            m.ensure(forward == [p[::-1] for p in reverse], name+' direction mismatch')
            maps.append(set(forward))
        a, b = maps
        old, before = score.score(ref, truth, a)
        new, after = score.score(ref, truth, b)
        row = dict(name=name, eligible=old['eligible'], before=len(before), after=len(after),
                   previous_other=len(a-before), remaining_other=len(b-after),
                   gained=len(after-before), lost=len(before-after), new_other=len((b-after)-(a-before)))
        if name == 'moving.echo-4-12-0-0':
            row['restored'] = sorted(b-a)
            row['still_excluded'] = [i for i in range(32, 41) if (i,i) not in b]
            m.ensure(b-a == {(i,i) for i in (32,33,35,36,37,39,40)}
                     and row['still_excluded'] == [34,38], 'Unexpected recovery in regression')
        return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for option in ('prior', 'candidate'):
        p.add_argument('--'+option, type=Path, nargs=2, required=True, metavar=('CLI','FFMPEG'))
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--cache', type=Path)
    p.add_argument('--offline', action='store_true')
    args = p.parse_args()
    root = args.out.parent
    m.ensure(not args.out.exists(), 'Choose a fresh output file')
    rows = []
    with TemporaryDirectory(dir=root) as td:
        for name in ['moving', 'bus', 'mobile']:
            ref = (check.synthetic(name) if name == 'moving' else
                   m.decode(m.source(bench.BY_ID[name], args.cache, Path(td),
                                     args.offline, 16*2**30), m.N, True))
            for label, data, truth in fixtures(ref, name):
                m.room(root, 16*2**30)
                row = run(root, name+'.'+label, ref, data, truth, [args.prior, args.candidate])
                rows.append(row)
                print(row['name'], row['gained'], row['lost'], row['new_other'], flush=True)
    m.ensure(len(rows) == 74, 'Incomplete set')
    bench.put(args.out, rows)
    m.ensure(not any(row['lost'] or row['new_other'] for row in rows), 'Regression')


if __name__ == '__main__':
    main()
