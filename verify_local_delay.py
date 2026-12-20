"""Reconstruct the edit lists and the two persistence rules from the published votes."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

from verify_two_clocks import edits


def verify(rows, scenes):
    wanted = set(product(scenes, ['offset', 'odd', 'replay', 'restart', 'mix5', 'mix15', 'mix25'],
                         [28, 39]))
    result = Counter()
    by_case = {}
    for r in rows:
        case = r['case']
        wanted.remove((r['scene'], case, r['crf']))
        a, b = edits(case)
        assert (a, b) == (r['left'], r['right'])
        votes = {(i, j): (region, shift) for i, j, region, shift in r['votes']}
        assert len(votes) == len(r['votes'])
        pairs = set(map(tuple, r['shared']))
        assert votes.keys() <= pairs
        stable = set()
        for i, j in votes:
            assert 7 <= i < len(a)-7 and 7 <= j < len(b)-7
            if (i-1, j-1) in votes and (i+1, j+1) in votes:
                regions, delays = zip(*(votes[i+k, j+k] for k in (-1, 0, 1)))
                if len(set(regions)) == 1 and min(delays)*max(delays) > 0:
                    if max(map(abs, delays)) <= 2*min(map(abs, delays)):
                        stable.add((i, j))
        complete = set.intersection(*[{(i+k, j+k) for i, j in pairs} for k in range(-8, 9)])
        assert stable == set(map(tuple, r['stable']))
        assert stable & complete == set(map(tuple, r['strict']))
        assert len(complete) == r['complete']
        result.update(comparisons=1, eligible=sum(b.count(k) == 1 for k in a), complete=len(complete))
        for method in ('native', 'shared', 'votes', 'stable', 'strict'):
            positions = [p[:2] for p in r[method]]
            assert all(i < x and j < y for (i, j), (x, y) in zip(positions, positions[1:]))
            n = Counter()
            for i, j in positions:
                assert 0 <= i < len(a) and 0 <= j < len(b)
                n['off' if a[i] != b[j] else 'repeat' if b.count(a[i]) > 1 else 'good'] += 1
            for k in ('good', 'off', 'repeat'):
                result[method+'_'+k] += n[k]
            by_case.setdefault(case, Counter())[method] += n['off']
    assert not wanted
    return dict(result), by_case


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        sys.exit('Pass the results JSON and keep assertions enabled')
    data = json.loads(Path(sys.argv[1]).read_text())
    for key, scenes in [('prior', ['strip', 'badge', 'quiet', 'dial']), ('fresh', ['ribbons'])]:
        group = [r for r in data['rows'] if r['scene'] in scenes]
        totals, cases = verify(group, scenes)
        assert totals == data[key]
        print(key, json.dumps(dict(counts=totals, wrong_by_case=cases), indent=2))
    assert len(data['rows']) == 70
