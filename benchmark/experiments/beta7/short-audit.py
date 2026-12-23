# SPDX-License-Identifier: LGPL-2.1-or-later
"""Count proposals separately from the actual first pass. No video tools needed."""
from collections import Counter
import json
from pathlib import Path

here = Path(__file__).resolve().parent


def require(test, name):
    if not test:
        raise ValueError(name)


def check():
    runs = json.loads((here / 'short-results.json').read_bytes())
    previous = json.loads((here / 'first-results.json').read_bytes())
    for group, n in [('browser', 12), ('native', 12), ('controls', 36), ('challenge', 35)]:
        rows = runs[group]
        require(len({row['name'] for row in rows}) == len(rows) == n, group)
        if group in ('browser', 'native'):
            before = {r['name']: r[group] for r in previous['cases'][-12:]}
            require(set(before) == {r['name'] for r in rows}, group)
            print(group, 'missed', sum(r['missed'] for r in before.values()))
        for decision in ('local', 'wider', 'guarded', 'temporal'):
            counts, distinct = Counter(), set()
            for row in rows:
                r = row[decision]
                name = row['name']
                coords = set(map(tuple, r['fresh']))
                require(len(coords) == len(r['fresh']) == r['correct'] + r['wrong'] + r['ambiguous'], name)
                source = 'wider' if decision in ('guarded', 'temporal') else 'local'
                require(coords <= set(map(tuple, row[source]['fresh'])), name)
                if group in ('browser', 'native'):
                    require(r['correct'] <= before[name]['missed'], name)
                else:
                    kind, at = name.split('-')
                    expected = {'clean': 'correct', 'duplicate': 'ambiguous'}.get(kind, 'wrong')
                    require(not coords or (kind != 'clock' and coords == {(int(at), int(at))}
                                          and r[expected] == 1), name)
                counts.update({k: r[k] for k in ('correct', 'wrong', 'ambiguous')})
                distinct.update(coords)
            print(group, decision, dict(counts), 'distinct coordinates', len(distinct))
    for case in json.loads((here / 'short-proof.json').read_bytes()):
        name, delta = case['name'], case['delta']
        observed = [row['delta']['different'] for k in ('controls', 'challenge')
                    for row in runs[k] if row['name'] == name]
        require(observed == [case['observed']], name)
        for key, item in delta.items():
            equal = item['clean'] == item['edited']
            require(equal == (item['bytes'] == 0), name)
            require(equal == (key not in ('rgb', 'converted') and observed == [0]), name)
        print(name, 'different pixels', case['observed'], 'identical MP4', delta['mp4']['bytes'] == 0)


if __name__ == '__main__':
    check()
