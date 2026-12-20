"""Independently reconstruct edits and count decisions without video dependencies."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys


def edits(case):
    even = list(range(0, 128, 2))
    ids = even[4:]
    if case == 'odd':
        ids = list(range(1, 128, 2))
    elif case.startswith('mix'):
        ids = [None]*60
    elif case == 'restart':
        ids = ids[:24]+[None]*6+ids[34:]
    elif case == 'replay':
        ids = ids[:40]+ids[10:22]+ids[40:]
    return even, ids


def count(row):
    left, right = edits(row['case'])
    assert (left, right) == (row['left'], row['right'])
    c = Counter(comparisons=1, empty=int(not row['shared']))
    c['eligible'] = sum(right.count(k) == 1 for k in left)

    def result(i, j):
        assert 0 <= i < len(left) and 0 <= j < len(right)
        if left[i] != right[j]:
            return 'off'
        return 'correct' if right.count(right[j]) == 1 else 'repeat'

    for name in ('native', 'shared', 'withheld'):
        pairs = row[name]
        assert all(i < x and j < y for (i, j), (x, y) in zip(pairs, pairs[1:]))
        n = Counter(result(*p) for p in pairs)
        for k in ('correct', 'off', 'repeat'):
            c[name+'_'+k] = n[k]
        if name != 'withheld':
            c[name+'_missed'] = c['eligible'] - n['correct']
    assert all(pair in row['shared'] for pair in row['withheld'])
    p = row['proposal']
    if p['center'] is not None:
        outcome = result(*p['center'])
        for method in ('motion', 'global', 'local'):
            if method == 'global' and not p['global_ok']:
                break
            if method == 'local' and p['conflicts']:
                break
            c[method+'_'+outcome] += 1
            if c['empty']:
                c['empty_'+method+'_'+outcome] += 1
    return c


def verify(data):
    scenes = ['strip', 'badge', 'quiet', 'dial']
    cases = ['offset', 'odd', 'replay', 'mix5', 'mix15', 'mix25', 'restart']
    expected = set(product(scenes, cases, (28, 39)))
    total, fresh = Counter(), Counter()
    for row in data['rows']:
        expected.remove((row['scene'], row['case'], row['crf']))
        n = count(row)
        total.update(n)
        if row['scene'] == 'dial':
            fresh.update(n)
    assert not expected and dict(total) == data['totals']
    return dict(all_cases=dict(total), dial=dict(fresh))


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        sys.exit('Pass one results file and keep assertions enabled')
    print(json.dumps(verify(json.loads(Path(sys.argv[1]).read_text())), indent=2))
