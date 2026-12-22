# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare v44 and v45 on clean interruptions, different spacings and later windows."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replay import bench, compare, ensure, m, score
from blend_controls import SOURCES, TESTS, plan, delta
from cadence_probe import reference

LATER = ('crew', 'foreman', 'mobile', 'news')
# Start, period, weight, donor, clean slot, encoding. No edit in clean.
CHALLENGES = (
    ('clean', 6, 5, 0, 1, 8, 'avc'),
    ('clean_hevc', 5, 4, 0, 1, 11, 'hevc10'),
    ('clean_heavy', 3, 6, 0, 1, 8, 'crushed'),
    ('near', 4, 4, 1, -1, 9, 'avc'),
    ('back', 7, 5, 13, -1, 6, 'avc'),
    ('forward', 6, 7, 15, 1, 8, 'avc'),
    ('heavy', 3, 6, 12, 1, 8, 'crushed'),
    ('hevc', 5, 4, 14, -1, 11, 'hevc10'),
)


def fixture(spec):
    edits, clean = plan(spec)
    return (edits if spec[3] else []), clean


def execute(build, files, raw, root, truth):
    observations = []
    verify = compare._verify
    for direction in (1, -1):
        withheld = []

        def inspect(log, report, outputs, frames):
            result = verify(log, report, outputs, frames)
            blocked = report['regional']['temporal_mixes']
            ensure(not set(result).intersection(map(tuple, blocked)), 'Veto emitted')
            withheld.extend(tuple(p[::direction]) for p in blocked)
            return result

        with patch.object(compare, '_verify', inspect):
            pairs = compare.run(*build, 'regional', files[::direction], raw[::direction], root)
        observations.append(([p[::direction] for p in pairs], withheld))
    ensure(observations[0] == observations[1], 'Direction changed a map or decision')
    pairs, removed = observations[0]
    stats, _ = score.score(raw[0], truth, pairs)
    return dict(pairs=pairs, removed=removed, stats=stats)


def sample(root, ref, title, spec, builds, saved):
    name, _, _, weight, donor, _, codec = spec
    edits, clean = fixture(spec)
    data = list(ref)
    truth = [[i] for i in range(m.N)]
    for k in edits:
        data[k] = m.mix(ref[k], ref[k+donor], weight)
        truth[k].append(k+donor)
    files = [root/'a.mkv',root/'b.mkv']
    m.encode(ref, m.CLOCK, files[0], 'identity')
    m.encode(data, m.CLOCK, files[1], codec)
    if codec == 'hevc10':
        # One shared limited-range 8-bit decode, as in the fixed benchmark.
        proxy = m.decode(files[1],m.N)
        files[1] = root/'normalized.mkv'
        m.encode(proxy, m.CLOCK, files[1], 'identity')
        ensure(m.decode(files[1],m.N) == proxy, 'Normalization changed samples')
    raw = [m.decode(p,m.N) for p in files]
    ensure(raw[0] == ref, 'Reference changed')
    row = dict(title=title,trial=name,edits=edits,clean=clean,
               decoded=[sha256(b''.join(x)).hexdigest() for x in raw])
    if saved:
        ensure(all(saved[k] == v for k,v in row.items()),'Saved control drift')
        row['v44'] = saved['v44']
    else:
        row['v44'] = execute(builds['v44'],files,raw,root,truth)
    row['v45'] = execute(builds['v45'],files,raw,root,truth)
    return row


def lines(path):
    return list(map(json.loads, path.read_text().splitlines()))


def cases():
    for title in SOURCES:
        for spec in TESTS:
            yield 'original',title,spec
    for title in LATER:
        for spec in CHALLENGES:
            yield 'later',title,spec


def compare_control(old, new, edits):
    # All these fixtures change pixels on a single clock with no retiming.
    for item in (old,new):
        pairs = item['pairs']
        ensure(all(i==j and 0<=i<m.N for i,j in pairs) and pairs == sorted(pairs),
               'Unexpected frame time')
        ensure(item['stats']['eligible']==m.N-len(edits) and
               item['stats']['correct']==sum(j not in edits for _,j in pairs),
               'Clean count changed')
    return delta(old,new,edits)


def verify(path, probe):
    groups = {}
    saved = lines(HERE/'skipped.jsonl')
    ensure(len(saved)==len(SOURCES)*len(TESTS), 'Baseline incomplete')
    for k, ((group,title,spec), row) in enumerate(zip(cases(),lines(path),strict=True)):
        old, new = row['v44'],row['v45']
        ensure([title,spec[0]] == [row['title'],row['trial']], 'Wrong trial')
        edits, clean = fixture(spec)
        ensure((edits,clean) == (row['edits'],row['clean']), 'Wrong edits')
        if group=='original':
            ensure(all(saved[k][key] == row[key] for key in row if key!='v45'), 'Saved run changed')
        after, removed = compare_control(old,new,edits)
        previous, current = (set(map(tuple,r['removed'])) for r in (old,new))
        ensure(current == previous|removed and not current&after, 'Unexpected veto list')
        for kind in (group,group+'/'+spec[0]):
            groups.setdefault(kind,Counter()).update(cases=1,correct=new['stats']['correct'],
                missed=new['stats']['eligible']-new['stats']['correct'],
                blends=old['stats']['mixed_accepted'],withheld=len(removed),
                kept=int((clean,clean) in after),lost=0)
    baseline = lines(HERE/'v44-cadence.jsonl')
    ensure(len(baseline) == 28, 'Incomplete cadence controls')
    for old, new in zip(baseline,lines(probe),strict=True):
        ensure(all(old[k]==new[k] for k in ('title','trial','decoded','edits')), 'Probe drift')
        _, removed = compare_control(old,new,old['edits'])
        groups.setdefault('cadence', Counter()).update(cases=1,correct=new['stats']['correct'],
            blends=old['stats']['mixed_accepted'],withheld=len(removed),lost=0)
    for label, counts in groups.items():
        print(label,dict(counts))
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('v44','v45','cache','out','probe'):
        parser.add_argument('--'+key,type=Path)
    parser.add_argument('--floor-gib',type=int,default=16)
    args = parser.parse_args()
    if args.v45:
        ensure(args.cache and args.v44 and args.out and args.probe and args.floor_gib>=0,'Missing inputs')
        builds = {k:[(getattr(args,k)/n).resolve(strict=True) for n in ('framealign','ffmpeg')]
                  for k in ('v44','v45')}
        floor = args.floor_gib*2**30
        root = args.out.parent
        old = lines(HERE/'skipped.jsonl')
        current = None
        with args.out.open('x') as out:
            for k, (group,title,spec) in enumerate(cases()):
                m.room(root,floor)
                if current != (group,title):
                    current = (group,title)
                    entry = bench.BY_ID[title]
                    ensure(entry['split'] in ('development','evaluation'), 'Sealed input')
                    ref = (reference(title,args.cache,root,floor) if group=='later' else
                           m.decode(m.source(entry,args.cache,root,True,floor),m.N,True))
                with TemporaryDirectory(dir=root) as folder:
                    item = sample(Path(folder),ref,title,spec,builds,old[k] if group=='original' else None)
                print(json.dumps(item,separators=(',',':')),file=out,flush=True)
    verify(args.out or HERE/'moving-controls.jsonl',args.probe or HERE/'v45-cadence.jsonl')


if __name__=='__main__':
    main()
