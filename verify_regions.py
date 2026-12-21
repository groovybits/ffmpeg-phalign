"""Offline recount of regional votes. No FFmpeg, Rust or NumPy required."""
from collections import Counter
import json
from pathlib import Path

BITS = {1: 'whole64', 2: 'whole256', 4: 'halves', 8: 'quadrants', 16: 'broadcast',
        32: 'motion', 64: 'cascade', 128: 'phase', 256: 'anchored'}


def schedule():
    even = list(range(0, 128, 2))
    trimmed = even[4:]
    cases = {
        'offset': trimmed, 'odd': list(range(1, 128, 2)),
        'replay': trimmed[:40]+trimmed[10:22]+trimmed[40:],
        'mix5': [None]*60, 'mix15': [None]*60, 'mix25': [None]*60,
        'restart': trimmed[:24]+[None]*6+trimmed[34:],
    }
    for scene in ('strip', 'badge', 'quiet', 'dial', 'crossing', 'score', 'sweep'):
        if scene == 'sweep':
            solid = [0]*16 + [1]*16 + [2]*16 + [0]*16
            for q in (28, 39):
                yield 'score', 'other_program', q, even, list(range(128, 192))
                yield 'solid', 'holds', q, solid, solid
        for case, ids in cases.items():
            for q in (28, 39):
                yield scene, case, q, even, ids


def pairs(row):
    base = [tuple(p) for p in row['shared']]
    assert all(a < c and b < d for (a, b), (c, d) in zip(base, base[1:]))
    votes = {(i, j): value for i, j, value in row['votes']}
    assert len(votes) == len(row['votes'])
    for (i, j), value in votes.items():
        assert 0 < value < 512 and abs(i-j) <= 96
        assert all((i-a)*(j-b) > 0 for a, b in base)
        assert not value & 1 or value & 64
        assert not value & 128 or value & 32
        assert bool(value & 256) == (bool(value & 128) and any(
            abs(i-a) <= 12 and i-a == j-b for a, b in base))
    profiles = {name: [p for p, mask in votes.items() if mask & bit]
                for bit, name in BITS.items()}
    profiles['shared'] = base
    profiles['ties'] = [p for p, mask in votes.items() if mask & 65 == 64]
    moving = profiles['motion']
    profiles['motion_run'] = [(i, j) for i, j in moving
                              if (i-1, j-1) in moving and (i+1, j+1) in moving]
    assert set(profiles['phase']) <= set(profiles['motion_run'])
    return profiles


def recount(rows):
    total = Counter()
    for r in rows:
        a, b = r['left'], r['right']
        unique = {i for i in a if a.count(i) == b.count(i) == 1}
        total.update(trials=1, eligible=len(unique))
        for method, proposals in pairs(r).items():
            assert len({i for i, _ in proposals}) == len({j for _, j in proposals}) == len(proposals)
            assert all(0 <= i < len(a) and 0 <= j < len(b) for i, j in proposals)
            right = sum(a[i] == b[j] and a[i] in unique for i, j in proposals)
            wrong = sum(a[i] != b[j] for i, j in proposals)
            total[method+'_correct'] += right
            total[method+'_wrong'] += wrong
            total[method+'_repeat'] += len(proposals)-right-wrong
            if method == 'shared':
                total['missed'] += len(unique)-right
    return dict(total)


def main():
    if not __debug__:
        raise SystemExit('Enable assertions')
    data = json.loads(Path(__file__).with_name('regions.json').read_text())
    rows = data['rows']
    assert len(rows) == 102
    for r, spec in zip(rows, schedule(), strict=True):
        assert tuple(r[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == spec
    groups = {'prior': rows[:56], 'fresh': rows[56:84], 'controls': rows[84:88],
              'confirm': rows[88:]}
    assert data['totals'] == {k: recount(v) for k, v in groups.items()}
    print('All', recount(rows))
    errors = Counter()
    for r in rows:
        for i, j in pairs(r)['anchored']:
            if r['left'][i] != r['right'][j]:
                assert r['right'][j] is None
                errors[r['case']] += 1
    print('Anchored errors by edit', dict(errors))


if __name__ == '__main__':
    main()
