# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify the release comparison against fixed, independently labelled cases."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import (read, checked_pairs, count, validate_trace, validate_truth, project,
                   FIELDS, KEYS, ensure, m, ROOT, bench, ORDERS)
from candidate import fingerprint
from release_replay import cases, GROUPS
import score

SAVED = HERE/'fields2.json'
INPUTS = {'maps.jsonl': '10e0d97974f49bbc8935576a5f50cc3a57b3f883506d3f34772c06b694c20724',
          'v50.json': 'ebdbd93664262fb2c066f0ebd90d830b1ae18a615df19215ec69faca556c796a'}
CATEGORIES = {
    'rate': 'motion_2x linear_2x half_rate 30_to_25 variable_pts clock_drift pulldown_32'.split(),
    'edits': 'gap_48 drop_one head_trim ad_insert blackout freeze replay'.split(),
    'picture': ['levels', 'ticker', 'downscale'],
    'compression': ['crushed', 'avc', 'hevc10'],
    'identity': ['identity'],
    'unrelated': ['unrelated'],
}


def category(recipe):
    if recipe.startswith(('tff_', 'native_', 'bff_')):
        return 'field'
    group, = [key for key, names in CATEGORIES.items() if recipe in names]
    return group


def plan():
    for track, split, folder in GROUPS:
        names = [r['id']+'.'+c for r in bench.SOURCES
                 if (r['track'], r['split']) == (track, split) for c in cases(r)]
        yield folder, split, names


def fixtures():
    for f, digest in INPUTS.items():
        ensure(m.sha(HERE/f) == digest, 'Changed baseline '+f)
    wanted = {name: split for _, split, names in plan() for name in names}
    ensure(Counter(wanted.values()) == {'development': 176, 'evaluation': 210}, 'Changed scope')
    rows = {}
    for line in (HERE/'maps.jsonl').read_text().splitlines():
        r = json.loads(line)
        name = r['source']+'.'+r['case']
        if name in wanted:
            ensure(name not in rows and r['split'] == wanted[name], 'Unexpected case '+name)
            rows[name] = r
    ensure(rows.keys() == wanted.keys(), 'Missing cases')
    return rows


def collect(root, rows):
    environment = None
    runs = {}
    files = [ROOT/'sources.json', *ROOT.glob('*.py'), HERE/'replay.py', HERE/'release_replay.py']
    for folder, _, names in plan():
        manifest = read(root/folder/'run.json')
        ensure(manifest.pop('expected') == names, 'Changed test list')
        if environment is None:
            environment = manifest
        ensure(environment == manifest, 'Changed build or tools')
        ensure(manifest['files'] == {f.name: m.sha(f) for f in files}, 'Changed replay')
        for name in names:
            r = rows[name]
            raw = read(root/folder/(name+'.json'))
            ensure(all(raw[k] == r[k] for k in (*FIELDS, 'unique')), name+' input changed')
            t = project(raw, 'fields2')
            stats = count(r, set(map(tuple, t['pairs'])))
            for order in ORDERS:
                measured = raw['scores'][order]['regional']
                ensure(measured['ambiguous'] == 0 and all(measured[k] == stats[k] for k in KEYS),
                       name+' score changed')
            record = dict(cpu_us=t['cpu_us'], sha256=fingerprint(t))
            if fingerprint(t) != fingerprint(r['v42']):
                record['trace'] = {k: v for k, v in t.items() if k != 'cpu_us'}
            runs[name] = record
    return dict(environment=environment, cases=runs)


def unpack(row, record):
    t = dict(record.get('trace', row['v42']), cpu_us=record['cpu_us'])
    ensure(fingerprint(t) == record['sha256'], 'Trace digest mismatch')
    pairs = checked_pairs(row, t['pairs'])
    validate_trace(t, pairs)
    return t, pairs


def check_change(row, old, new):
    before, prior = unpack(row, old)
    after, pairs = unpack(row, new)
    ensure(pairs <= prior, 'Unexpected new match')
    ensure(not ((prior-pairs) & validate_truth(row)), 'Lost good pair')
    if prior == pairs:
        ensure(old['sha256'] == new['sha256'], 'Changed output on identical map')
    else:
        ensure(row['case'].endswith('_wrong'), 'Unexpected changed case')
        distances = dict(zip(map(tuple, before['pairs']), before['distance'], strict=True))
        ensure(after['distance'] == [distances[tuple(p)] for p in after['pairs']], 'Distance drift')
    return prior, pairs


def verify(rows, runs):
    ensure(runs.keys() == rows.keys() and len(rows) == 386, 'Incomplete run')
    baseline = read(HERE/'v50.json')['cases']
    totals = defaultdict(Counter)
    removed = {}
    for name, r in rows.items():
        prior, pairs = check_change(r, baseline[name], runs[name])
        if prior != pairs:
            removed[name] = [list(p) for p in sorted(prior-pairs)]
        for build, coords in (('v50', prior), ('fields2', pairs)):
            stats = count(r, coords)
            if build == 'fields2':
                ensure(stats['accepted'] == stats['correct'], 'Incorrect pair in '+name)
            keep = ('correct', 'eligible', 'missed', 'accepted', 'wrong_time',
                    'cases', 'empty', 'targets', 'perfect')
            values = {key: stats[key] for key in keep}
            values['ceiling'] = score.ceiling(r['unique'])
            for group in ('all', category(r['case']), 'recipe/'+r['case']):
                totals['/'.join((r['split'], build, group))].update(values)
    return dict(totals=dict(totals), removed=removed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path)
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    rows = fixtures()
    if args.run:
        result = collect(args.run, rows)
        result['summary'] = verify(rows, result['cases'])
        if args.save:
            bench.put(SAVED, result)
        else:
            prior = read(SAVED)
            ensure(prior['summary'] == result['summary'] and all(
                prior['cases'][n]['sha256'] == r['sha256'] for n, r in result['cases'].items()),
                'Replay changed')
    else:
        ensure(not args.save, '--save requires --run')
        result = read(SAVED)
        ensure(result['summary'] == verify(rows, result['cases']), 'Summary changed')
    for k, v in sorted(result['summary']['totals'].items()):
        if k.endswith('/all') or ('evaluation/fields2/' in k and '/recipe/' not in k):
            print(k, dict(v))
    print('Withheld', result['summary']['removed'])


if __name__ == '__main__':
    main()
