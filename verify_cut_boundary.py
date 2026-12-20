"""Validate the recorded maps and event totals with the Python standard library."""
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import pairwise
import json
from pathlib import Path
import sys


def ground_truth(row):
    ids = row['ids']
    counts = Counter(ids)
    assert all(0 <= i < 80 for i in ids)
    # Only absent source runs strictly inside the retained interval are events.
    # Reordering and identical copies do not imply any source deletion.
    events = {(0, i+1, k-i-1) for i, k in pairwise(sorted(counts)) if k > i+1}
    modified = set(row['altered'])
    eligible = {(i, j) for j, i in enumerate(ids) if counts[i] == 1 and j not in modified}
    return eligible, events


def stats(row):
    eligible, events = ground_truth(row)
    pairs = list(map(tuple, row['pairs']))
    assert all(i < u and j < v for (i, j), (u, v) in pairwise(pairs))
    assert all(0 <= i < 80 and 0 <= j < len(row['ids']) for i, j in pairs)
    assert len(eligible) == row['eligible']
    assert len(set(pairs) & eligible) == row['correct']
    assert len(set(pairs) - eligible) == row['wrong']
    for name, n, rate in [('left', 80, '60000/1001'), ('right', len(row['ids']), row['rate'])]:
        expected = [int(i*1000/Fraction(rate) + Fraction(1, 2)) for i in range(n)]
        assert row[name+'_pts'] == expected

    def event_set(key):
        items = set(map(tuple, row[key]))
        assert len(items) == len(row[key])
        return items

    direct = event_set('direct')
    raw, guarded, kept = map(event_set, ('raw', 'guarded', 'kept'))
    assert kept <= guarded <= raw and not direct & raw
    allowed, immediate = set(), set()
    for (x, y), (u, v) in pairwise(pairs):
        m, n = u-x, v-y
        if m == n or max(m, n) > 32:
            continue
        side = int(m < n)
        origin = y if side else x
        if min(m, n) == 1:
            immediate.add((side, origin+1, abs(m-n)))
        else:
            allowed.update((side, origin+k, abs(m-n)) for k in range(1, min(m, n)+1))
    assert immediate == direct and raw <= allowed
    result = Counter(clips=1, eligible=len(eligible), missed=len(eligible-set(pairs)),
                     accepted=len(pairs), wrong=row['wrong'], events=len(events))
    for key, items in [('direct', direct), ('before', raw), ('guarded', guarded),
                       ('after', kept), ('total', kept | direct)]:
        result[key] = len(items & events)
        result[key+'_off'] = len(items - events)
    result['lost'] = len((raw-kept) & events)
    result['open'] = len(events-(kept | direct))
    return result


def verify(path):
    rows = list(map(json.loads, Path(path).read_text().splitlines()))
    assert len({(r['group'], r['scene'], r['crf'], r['case']) for r in rows}) == len(rows)
    totals = defaultdict(Counter)
    for r in rows:
        group = 'rate' if r['case'] in ('half', 'fifths') else r['group']
        for label in (group, 'all'):
            totals[label].update(stats(r))
    assert {k: d['clips'] for k, d in totals.items()} == {
        'fixed': 64, 'new': 32, 'rate': 24, 'stress': 56, 'shifted': 24, 'all': 200}
    return {k: dict(c) for k, c in totals.items()}


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        sys.exit('Use Python with assertions and pass the recorded JSON Lines file')
    print(json.dumps(verify(sys.argv[1]), indent=2))
