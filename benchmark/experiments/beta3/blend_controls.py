# SPDX-License-Identifier: LGPL-2.1-or-later
"""Protect clean frames between blends. Verify compiled outputs in both directions."""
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
from cadence_probe import TITLES, TRIALS
from replay import bench, m, compare, score, ensure

# Kept centers include the hard negatives from development. Change phase,
# direction, compression and clock-independent edit spacing on fresh controls.
SOURCES = ('crew','foreman','portrait-active','bus','mobile')
TESTS = (
    ('early', 8, 5, 12, 1, 4, 'avc'),
    ('middle', 8, 5, 12, 1, 11, 'avc'),
    ('late', 8, 5, 12, 1, 19, 'avc'),
    ('prior', 3, 6, 14, -1, 10, 'avc'),
    ('hevc', 7, 5, 16, 1, 8, 'hevc10'),
    ('heavy', 4, 4, 13, -1, 14, 'crushed'),
)


def plan(test):
    name, start, step, weight, donor, skip, codec = test
    edits = list(range(start, m.N-1, step))
    clean = edits.pop(skip)
    return edits, clean


def run(root, ref, name, test, builds):
    title, _, _, weight, donor, _, codec = test
    edits, clean = plan(test)
    data = list(ref)
    truth = [[k] for k in range(m.N)]
    for i in edits:
        data[i] = m.mix(ref[i], ref[i+donor], weight)
        truth[i].append(i+donor)
    files = [root/'a.mkv', root/'b.mkv']
    m.encode(ref, m.CLOCK, files[0], 'identity')
    m.encode(data, m.CLOCK, files[1], codec)
    if codec == 'hevc10':
        # As in bench.run_case, share one normalized decode between engines.
        proxy = m.decode(files[1], m.N)
        files[1] = root/'normalized.mkv'
        m.encode(proxy, m.CLOCK, files[1], 'identity')
        ensure(m.decode(files[1], m.N) == proxy, '10-bit proxy changed')
    raw = [m.decode(p, m.N) for p in files]
    ensure(raw[0] == ref, 'Reference changed')
    row = dict(title=name, trial=title, edits=edits, clean=clean,
               decoded=[sha256(b''.join(deck)).hexdigest() for deck in raw])
    for version, build in builds.items():
        orders = []
        verify = compare._verify
        for direction in (1,-1):
            marked = []

            def observe(log, report, outputs, frames):
                pairs = verify(log, report, outputs, frames)
                key = report['regional']
                vetoes = key['temporal_mixes'] if version == 'v44' else []
                marked.extend(tuple(p[::direction]) for p in vetoes)
                return pairs

            with patch.object(compare,'_verify',observe):
                pairs = compare.run(*build, 'regional', files[::direction], raw[::direction], root)
            orders.append(([p[::direction] for p in pairs],marked))
        ensure(orders[0] == orders[1], 'Changed with input order')
        pairs, marked = orders[0]
        stats, _ = score.score(ref,truth,pairs)
        row[version] = dict(pairs=pairs, removed=marked, stats=stats)
    return row


def delta(old, new, edits):
    before, after = [set(map(tuple,r['pairs'])) for r in (old,new)]
    for group, r in ((before,old), (after,new)):
        ensure(len(group) == r['stats']['accepted'] == len(r['pairs']), 'Invalid counts')
        ensure(sum(j in edits for i,j in group) == r['stats']['mixed_accepted'], 'Invalid blend count')
    removed = before-after
    ensure(not after-before and all(j in edits for i,j in removed), 'Lost a clean pair or added a pair')
    ensure(old['stats']['correct'] == new['stats']['correct'], 'Correct count changed')
    return after, removed


def verify(controls, probe):
    extra = list(map(json.loads,controls.read_text().splitlines()))
    before, after = [list(map(json.loads,p.read_text().splitlines())) for p in (HERE/'cadence_probe.jsonl',probe)]
    ensure([(r['title'],r['trial']) for r in extra] == [(t,c[0]) for t in SOURCES for c in TESTS],
           'Incomplete skipped-center tests')
    ensure([(r['title'],r['trial']) for r in before] == [(t,c) for t in TITLES for c in TRIALS],
           'Incomplete cadence tests')
    counts = Counter()
    for old, new in zip(before,after,strict=True):
        ensure(all(old[k]==new[k] for k in ('decoded','title','trial','edits')), 'Changed input')
        pairs, removed = delta(old,new,old['edits'])
        ensure(set(map(tuple,old['lost'])) <= pairs, 'A previous hard negative disappeared')
        counts.update(correct=old['stats']['correct'],protected=len(old['lost']),
                      blends=old['stats']['mixed_accepted'],withheld=len(removed))
    print('Cadence controls', dict(counts))
    counts = Counter()
    for r in extra:
        spec = next(c for c in TESTS if c[0]==r['trial'])
        ensure((r['edits'],r['clean']) == plan(spec), 'Fixture drift')
        old,new = r['v43'],r['v44']
        pairs, removed = delta(old,new,r['edits'])
        ensure(removed == set(map(tuple,new['removed'])), 'Unexplained map change')
        counts.update(correct=old['stats']['correct'],centers_kept=int((r['clean'],r['clean']) in pairs),
                      blends=old['stats']['mixed_accepted'],withheld=len(removed))
    print('Skipped centers',dict(counts))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('v43','v44','cache','out','probe'):
        parser.add_argument('--'+key, type=Path)
    parser.add_argument('--floor-gib', type=int, default=16)
    args = parser.parse_args()
    if args.v44:
        ensure(args.cache and args.v43 and args.out and args.floor_gib>=0,'Missing inputs')
        builds = {k:[(getattr(args,k)/n).resolve(strict=True) for n in ('framealign','ffmpeg')]
                  for k in ('v43','v44')}
        floor = args.floor_gib * 2**30
        root = args.out.parent
        with args.out.open('x') as out:
            for title in SOURCES:
                ensure(bench.BY_ID[title]['split'] != 'reserve', 'Reserved input')
                ref = m.decode(m.source(bench.BY_ID[title],args.cache,root,True,floor),m.N,True)
                for spec in TESTS:
                    m.room(root,floor)
                    with TemporaryDirectory(dir=root) as folder:
                        item = run(Path(folder),ref,title,spec,builds)
                    print(json.dumps(item,separators=(',',':')),file=out,flush=True)
    verify(args.out or HERE/'skipped.jsonl', args.probe or HERE/'v44-cadence.jsonl')
