# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reconstruct edit labels and compare exact pair coordinates using only Python."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from experiments.ticker import verify as base
from experiments.ticker.verify import check

GROUPS = {
    'challenge': 'short late none two repeat shift patch other-window other-title mix4 mix12 across donor raised'.split(),
    'sweep': [f'sweep{d}{s}' for d in (4, 8, 12) for s in ('+1', '-1')],
    'stagger': [f'stagger{d}{s}' for d in (4, 8) for s in ('+1', '-1')],
}
GROUPS['bus'] = GROUPS['challenge'] + GROUPS['sweep']
GROUPS['bus-stagger'] = GROUPS['stagger']


def truth(s):
    # Reconstruct from the sequence specification independently of the encoder.
    removed = {'none': set(), 'short': {11, 12, 13}, 'late': set(range(31, 38)),
               'two': {9, 10, 11, 30, 31, 32, 33}}.get(s, {16, 17, 18, 19})
    invalid = {'patch': {8, 25, 39}, 'mix4': {25}, 'mix12': {10}, 'across': {15},
               'donor': {20}, 'repeat': set(range(10, 16)) | set(range(30, 36))}.get(s, set())
    if s.startswith('sweep'):
        invalid = {5, 10, 14, 22, 26, 30, 34, 38, 42}
    if s.startswith('stagger'):
        removed = set(range(26, 32))
        invalid = {4, 9, 13, 19, 23, 35, 39, 44}
    if s in ('other-title', 'other-window'):
        return set()
    offset = 3 if s == 'shift' else 0
    return {(i+offset, j) for j, i in enumerate(sorted(set(range(48))-removed))
            if i not in invalid and i+offset < 48}


def stress(path, group):
    data = json.loads(path.read_text())
    check(data['scope'] == 'CLI and FFmpeg in both orders', 'Wrong scope')
    rows = {r['name']: r for r in data['cases']}
    titles = ('bus',) if group.startswith('bus') else ('crew', 'akiyo')
    names = {k+'.'+s for k in titles for s in GROUPS[group]}
    check(set(rows) == names and len(data['cases']) == len(names), 'Missing or duplicate control')
    for name, r in rows.items():
        gold = truth(name.split('.')[1])
        pairs = list(map(tuple, r['pairs']))
        check(len(r['streams']) == 2 and all(re.fullmatch('[a-f0-9]{64}', h) for h in r['streams']),
              name+' invalid stream digests')
        check(list(map(tuple, r['truth'])) == sorted(gold), name+' incorrect labels')
        check(all(i < k and j < l for (i, j), (k, l) in zip(pairs, pairs[1:])), name+' unordered')
        check(not r['wrong'] and set(pairs) <= gold, name+' false match')
    return rows


def verify(root):
    groups = {}
    quality = []
    missed = {}

    def count(label, eligible, old, new):
        row = groups.setdefault(label, [0, 0, 0, 0])
        groups[label] = [x+y for x, y in zip(row, [1, eligible, len(old), len(new)])]

    for fresh in (False, True):
        file = 'candidate-fresh.json' if fresh else 'candidate.json'
        old = base.read(HERE.parent/'ticker'/file, fresh)
        new = base.read(root/'v36'/file, fresh)
        for name, row in new.items():
            before = old[name]
            check(row['streams'] == before['streams'], name+' inputs changed')
            a, e = base.inspect(before)
            b, f = base.inspect(row)
            check(a <= b and not e and not f, name+' regression')
            check(row['unchanged'] == before['unchanged'], name+' identical-picture count changed')
            _, title, other, kind = name.split('.')
            count('fixed', row['eligible'], a, b)
            if title != other:
                count('foreign', 0, a, b)
                continue
            count(kind, row['eligible'], a, b)
            if kind == 'different':
                count('target '+title, row['eligible'], a, b)
                missed[file, name] = base.GOLD - b
                quality.append(dict(file=file, name=name, verified=len(b), added=len(b-a)))

    q = json.loads((root/'v36/quality-ticker.json').read_text())
    check(q == dict(metrics=['PSNR', 'SSIM', 'VMAF NEG'], cases=quality), 'Quality coverage changed')
    # The optional diagnostic is checked against every unpaired true coordinate.
    trace = json.loads((HERE/'misses.json').read_text())
    counts = Counter()
    for item in trace['cases']:
        key = item['file'], item['name']
        check(key in missed and [(i,j) for i,j,_ in item['misses']] == sorted(missed.pop(key)),
              'Miss trace differs from final map')
        counts.update(why for _,_,why in item['misses'])
    check(not missed and dict(counts) == trace['reasons'] ==
          dict(half=65, sparse=56, direction=14, rival=8, near=2), 'Incorrect diagnostic totals')
    for group in GROUPS:
        old, new = [stress(root/v/(group+'.json'), group) for v in ('v33', 'v36')]
        for name, row in new.items():
            before = old[name]
            check(row['streams'] == before['streams'], name+' inputs changed')
            a, b = [set(map(tuple, r['pairs'])) for r in (before, row)]
            check(a <= b and not before['program'] and sorted(b-a) == list(map(tuple, row['program'])),
                  name+' lost pair or incorrect attribution')
            count(group, len(row['truth']), a, b)
            count('controls', len(row['truth']), a, b)
    for label, (cases, eligible, a, b) in groups.items():
        print(f'{label:14} {cases:2} cases, {a} -> {b} of {eligible}, +{b-a}, {eligible-b} missed')
    check(groups['different'] == [8, 344, 103, 199] and groups['offset'] == [8, 344, 90, 117]
          and groups['target crew'] == [4, 172, 78, 159] and groups['target akiyo'] == [4, 172, 25, 40]
          and groups['fixed'] == [64, 2064, 1112, 1235] and groups['controls'] == [72, 2553, 0, 1263],
          'Published measurements changed')
    print('No incorrect pairs. Every prior correct coordinate retained.')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results', nargs='?', type=Path, default=HERE)
    verify(ap.parse_args().results)
