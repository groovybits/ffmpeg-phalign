"""Recount the published frame identities with Python 3.10 or newer."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys


def verify(data):
    result = defaultdict(Counter)
    cases = set()
    for row in data['rows']:
        key = (row['group'], row['case'], row['crf'])
        assert key not in cases
        cases.add(key)
        a, b = row['left_ids'], row['right_ids']
        counts = Counter(a), Counter(b)
        eligible = sum(counts[0][v] == counts[1][v] == 1 for v in set(a))
        seen = set()
        n = Counter(eligible=eligible, comparisons=1, correct=0, repeats=0, wrong=0,
                    lost=0, previous_repeats=0, previous_wrong=0)
        for kind in ('kept', 'withheld'):
            for i, j in row[kind]:
                assert (i,j) not in seen and 0 <= i < len(a) and 0 <= j < len(b)
                seen.add((i,j))
                if a[i] != b[j]:
                    n['previous_wrong'] += 1
                    n['wrong'] += kind == 'kept'
                elif counts[0][a[i]] != 1 or counts[1][b[j]] != 1:
                    n['previous_repeats'] += 1
                    n['repeats'] += kind == 'kept'
                else:
                    n['lost' if kind == 'withheld' else 'correct'] += 1
        assert len({i for i,j in seen}) == len(seen)
        assert [j for i,j in sorted(seen)] == sorted({j for i,j in seen})
        n['missed'] = eligible-n['correct']
        assert all(row[k] == v for k,v in n.items() if k != 'comparisons')
        for group in ('all', row['group']):
            result[group].update(n)
    assert {k:dict(v) for k,v in result.items()} == data['totals']
    assert len(cases) == 58
    assert all((g,c,q) in cases for g,c,_ in cases for q in (24,38))
    return dict(result)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        sys.exit('Pass the JSON results file and keep assertions enabled')
    print(json.dumps(verify(json.loads(Path(sys.argv[1]).read_text())), indent=2))
