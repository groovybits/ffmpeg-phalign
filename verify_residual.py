"""Check a recorded motion projection experiment against the reported changes."""
import json
from pathlib import Path
import sys

from test_residual import summarize


def verify(paths):
    rows = []
    for path in paths:
        report = json.loads(Path(path).read_text())
        assert summarize(report['rows']) == report['totals']
        rows.extend(report['rows'])
    expected = {
        # Encodes, valid additions, valid kept, invalid additions, invalid kept.
        'grid': (48, 3, 3, 0, 0),
        'restart': (24, 3, 2, 11, 0),
        'fresh': (36, 0, 0, 0, 0),
        'stress': (36, 0, 0, 1, 0),
        'mirror': (24, 5, 1, 9, 0),
        'weak': (24, 8, 5, 17, 6),
        'fine': (77, 39, 1, 40, 5),
    }
    groups = summarize(rows)
    assert set(groups) == set(expected)
    for group, counts in groups.items():
        got = tuple(counts[k] for k in ('encodes','added_true','added_true_pass',
                                         'added_false','added_false_pass'))
        assert got == expected[group], (group, got)
        assert counts['removed_true'] == counts['removed_false'] == 0
    for row in rows:
        cutoff = .0025 if row['group'] == 'fine' else .015
        for pair in row['probes'] + row['added']:
            score = pair['score']
            assert pair['passed'] == (score is not None and score <= cutoff)
    clean = [p['score'] for r in rows if r['group']=='grid' for p in r['added'] if p['clean']]
    bad = [p['score'] for r in rows for p in r['added'] if not p['clean'] and p['score'] is not None]
    assert min(bad) < min(clean)
    print(f'{len(rows)} encodes checked. Lowest false {min(bad):.4%}, lowest grid gain {min(clean):.4%}.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    verify(sys.argv[1:])
