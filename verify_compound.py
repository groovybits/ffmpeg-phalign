"""Audit deletion and hold timing separately from unchanged exact picture pairs."""
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import pairwise
import json
from pathlib import Path
import sys

import verify_cut_boundary as checks


def expected(row):
    # Reconstruct the entire edited sequence independently from the inferred
    # deletion and repeated run. This includes the order of the two edits.
    ids = row['ids']
    counts = Counter(ids)
    repeated = [(i, n-1) for i, n in counts.items() if n > 1]
    _, events = checks.ground_truth(row)
    if len(events) != 1 or len(repeated) != 1:
        return None
    (side, first, size), = events
    (source, copies), = repeated
    rebuilt = [i for i in range(80) if not first <= i < first+size
               for _ in range(1 + copies*(i == source))]
    assert ids == rebuilt
    return side, first, size, source, ids.index(source), copies


def audit(row, proposals, withdrawn, fresh):
    truth, events = checks.ground_truth(row)
    goal = expected(row)
    prior = set(map(tuple, row['direct'] + row['kept']))
    veto = set(map(tuple, withdrawn))
    assert len(veto) == len(withdrawn) and veto <= set(map(tuple, row['kept']))
    count = Counter(raw_right=0, raw_wrong=0, confirmed_right=0, confirmed_wrong=0,
                    vetoed_right=len(veto & events), vetoed_wrong=len(veto-events),
                    tests=1, eligible=len(truth), events=len(events), compound=int(goal is not None),
                    prior_right=len(events & prior), prior_wrong=len(prior - events))
    for key in ('pairs', 'native') if fresh else ('pairs',):
        pairs = list(map(tuple, row[key]))
        assert all(i < u and j < v for (i, j), (u, v) in pairwise(pairs))
        assert all(0 <= i < 80 and 0 <= j < len(row['ids']) for i, j in pairs)
        count[key + '_accepted'] = len(pairs)
        count[key + '_wrong'] = len(set(pairs)-truth)
        count[key + '_missed'] = len(truth-set(pairs))
    if fresh:
        assert row['group'] == ('holdout' if row['scene'] == 1771 else 'fresh')
        assert row['rate'] == '60000/1001'
        for key, n in [('left_pts', 80), ('right_pts', len(row['ids']))]:
            assert row[key] == [int(i*1000/Fraction(60000, 1001)+Fraction(1, 2)) for i in range(n)]
    else:
        checks.stats(row)
    available = []
    for (i, j), (u, v) in pairwise(row['pairs']):
        m, n = u-i, v-j
        side = int(m < n)
        a, b, x, y = (j, v, i, u) if side else (i, u, j, v)
        retained = any(k == side and a < first < b for k, first, _ in prior)
        if 2 <= min(m, n) < max(m, n) <= 32 and (min(m, n) >= 3 or retained):
            count['screened_windows'] += 1
            if retained and not any(k == side and a < first < b for k, first, _ in veto):
                continue
            available.append((side, a, b, x, y))
    count['tested_windows'] = len(available)
    count['tested_clips'] = int(bool(available))
    count['compound_in_window'] = int(goal is not None and any(
        side == 0 and a < goal[1] and goal[1]+goal[2] <= b and
        x <= goal[4] and goal[4]+goal[5] <= y
        for side, a, b, x, y in available))
    added = set()
    count['screened_clips'] = int(bool(count['screened_windows']))
    for *edit, strong in proposals:
        side, first, length, source, start, copies = edit
        assert 1 <= copies <= 4 and strong in (0, 1)
        assert source < first or source >= first+length
        # Index offsets are zero before the jump and increase by length
        # after it. The first occurrence of the held frame precedes copies.
        found = [w for w in available if w[0] == side and
                 w[1] < first and first+length <= w[2] and
                 w[1]+strong <= source <= w[2]-strong and w[3] <= start and start+copies <= w[4] and
                 w[2]-w[1]-w[4]+w[3] == length-copies]
        assert len(found) == 1
        _, a, _, x, _ = found[0]
        assert source == a + start - x + (length if source >= first+length else 0)
        available.remove(found[0])
        correct = tuple(edit) == goal
        count['raw_right' if correct else 'raw_wrong'] += 1
        if strong:
            count['confirmed_right' if correct else 'confirmed_wrong'] += 1
            added.add((side, first, length))
    assert not (added & prior)
    final = (prior - veto) | added
    count['final_right'] = len(events & final)
    count['final_wrong'] = len(final-events)
    count['lost'] = len((events & prior)-final)
    count['open'] = len(events-final)
    return count


def verify(file):
    rows = list(map(json.loads, Path(file).read_text().splitlines()))
    old = list(map(json.loads, Path(checks.__file__).with_name('cut-boundary.jsonl').read_text().splitlines()))
    assert len(old) == 200 and len(rows) == len(old)+60
    totals = defaultdict(Counter)
    seen = set()
    for n, r in enumerate(rows):
        fresh = n >= len(old)
        if fresh:
            key = r['scene'], r['crf'], r['case']
            assert key not in seen
            seen.add(key)
            row = r
        else:
            assert r['previous'] == n
            row = old[n]
        counts = audit(row, r['proposals'], r['withdrawn'], fresh)
        totals[row['group'] if fresh else 'fixed'].update(counts)
    assert seen == {(seed, q, case) for seed in (762, 913, 1771) for q in (27, 37)
                    for case in ('before','after','adjacent','lead_hold','single','double',
                                 'blend','hold','reverse_cut','clean')}
    assert [totals[k]['tests'] for k in ('fixed','fresh','holdout')] == [200,40,20]
    return {k: dict(sorted(v.items())) for k, v in totals.items()}


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        sys.exit('Pass the generated JSON Lines file and keep assertions enabled')
    print(json.dumps(verify(sys.argv[1]), indent=2))
