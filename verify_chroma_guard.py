"""Recount saved emitted pairs from source indices without running either matcher."""
import argparse
from collections import Counter
import json
from pathlib import Path

from verify_chroma_motion import schedules

HERE = Path(__file__).resolve().parent


def fresh_schedule():
    even = list(range(0, 128, 2))
    for scene in ('pennant_cb', 'pennant_cr', 'pennant_both'):
        for q in (28, 39):
            for case in ('odd', 'clean', 'half_sample', 'one_sample'):
                right = list(range(1, 128, 2)) if case == 'odd' else even
                yield scene, case, q, even, right
            yield scene, 'vertical', q, list(range(64)), list(range(64))


def verify_map(row):
    left, right = row['left'], row['right']
    for name in ('shared', 'guarded', 'native'):
        pairs = row[name]
        assert all(0 <= x < len(left) and 0 <= y < len(right) for x, y in pairs)
        assert all(a < x and b < y for (a, b), (x, y) in zip(pairs, pairs[1:]))
    before = {tuple(p) for p in row['shared']}
    after = {tuple(p) for p in row['guarded']}
    assert after <= before
    for i, j in before - after:
        assert left[i] != right[j]
        # The veto needs three adjacent matched centers, each with two neighbors.
        assert (i-1, j-1) in before and (i+1, j+1) in before
        assert 2 <= i < len(left)-2 and 2 <= j < len(right)-2


def recount(rows):
    counts = Counter()
    for r in rows:
        a, b = r['left'], r['right']
        unique = {v for v in a if v is not None and a.count(v) == b.count(v) == 1}
        counts.update(trials=1, eligible=len(unique))
        for key in ('shared', 'guarded', 'native'):
            pairs = r[key]
            correct = sum(a[i] == b[j] and a[i] in unique for i, j in pairs)
            wrong = sum(a[i] != b[j] or a[i] is None for i, j in pairs)
            counts[key+'_correct'] += correct
            counts[key+'_wrong'] += wrong
            counts[key+'_repeat'] += len(pairs)-correct-wrong
            counts[key+'_missed'] += len(unique)-correct
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, nargs='?', default=HERE/'chroma-guard.json')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    data = json.loads(args.path.read_text())
    rows = data['rows']
    assert len(rows) in (30, 198)
    cases = list(fresh_schedule())
    groups = dict(fresh=rows[-30:], all=rows)
    if len(rows) == 198:
        previous = json.loads((HERE/'chroma-motion.json').read_text())['rows']
        groups['previous'] = rows[:168]
        cases = list(schedules()) + cases
        for new, old in zip(rows[:168], previous, strict=True):
            assert new['shared'] == old['shared'] and new['native'] == old['native']
    for row, expected in zip(rows, cases, strict=True):
        assert tuple(row[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == expected
        verify_map(row)
    assert data['totals'] == {k: recount(v) for k, v in groups.items()}
    for case in ('clean', 'half_sample', 'one_sample', 'vertical', 'odd'):
        subset = [r for r in rows[-30:] if r['case'] == case]
        # A control on which the baseline emitted nothing cannot test preservation.
        assert all(r['shared'] for r in subset)
        groups[case] = subset
    if len(rows) == 198:
        for name, scenes in [('two-plane', ('color_clock', 'orbit')),
                             ('one-plane', ('only_cb', 'only_cr'))]:
            groups[name] = [r for r in rows[:168] if r['case'] == 'odd' and r['scene'] in scenes]
    for name, subset in groups.items():
        counts = recount(subset)
        print(name, counts['trials'], 'trials,', counts['eligible'], 'eligible')
        for mode in ('shared', 'guarded', 'native'):
            print(mode, *(f'{m}={counts[mode+"_"+m]}' for m in ('correct', 'wrong', 'repeat', 'missed')))
    assert data['totals']['all']['guarded_wrong'] < data['totals']['all']['shared_wrong']


if __name__ == '__main__':
    main()
