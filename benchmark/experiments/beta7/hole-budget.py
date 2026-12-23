# SPDX-License-Identifier: LGPL-2.1-or-later
"""Count positions reachable inside measured short holes, before looking at pixels."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'beta6'))
import picture
from picture import fc, ensure, read, m


def clocks(a, b):
    # Reproduce the exact microsecond rule in short-gap.cjs on the saved
    # millisecond container clocks. Separately test quantization-aware limits.
    a, b = ([1000*(t-s[0]) for t in s] for s in (a, b))
    tick = a[1]
    deltas = [y-x for s in (a, b) for x, y in zip(s, s[1:])]
    if min(deltas) <= 0:
        return False, False
    exact = all(abs(dt-tick) <= 1 for dt in deltas)
    n = len(a)-1
    line = all(abs(t*n - i*s[-1]) <= n*1000 for s in (a, b) for i, t in enumerate(s))
    return exact, line and all(abs(t-u) <= 1000 for t, u in zip(a, b, strict=True))


def pools(points, times):
    out = {k: set() for k in ('short', 'microsecond', 'millisecond', 'long')}
    for (i, j), (x, y) in zip(points, points[1:]):
        gap = x-i-1
        if gap <= 0 or y-j != x-i:
            continue
        coords = {(i+n, j+n) for n in range(1, gap+1)}
        if gap > 4:
            out['long'].update(coords)
            continue
        out['short'].update(coords)
        a, b = times[0][i:x+1], times[1][j:y+1]
        flags = clocks(a, b)
        ensure(flags == clocks(b, a), 'Asymmetric clock')
        for key, good in zip(('microsecond', 'millisecond'), flags):
            if good:
                out[key].update(coords)
    return out


def inventory(driver):
    rows, before = picture.inputs()
    ensure(m.sha(picture.SAVED) == 'ac8d9515596d12bf468401ec1e31d52b1e39a04fb225541eab7303c2ee609dcd',
           'Check the measured ledger')
    current = read(picture.SAVED)
    picture.verify(rows, before, current)
    traces = {k: fc.unpack(row, current['cases'][k]) for k, row in rows.items()}
    lines = []
    for name, row in rows.items():
        a, b = row['pts_ms']
        pairs = traces[name][0]['pairs']
        values = [len(a), len(b), len(pairs)] + [1000*t for t in a+b] + [n for p in pairs for n in p]
        lines.append(' '.join(map(str, values)))
    run = subprocess.run([driver], input='\n'.join(lines)+'\n', stdout=subprocess.PIPE,
                         text=True, check=True, timeout=30)
    for (name, row), result in zip(rows.items(), run.stdout.splitlines(), strict=True):
        trace, accepted = traces[name]
        offers = pools(trace['pairs'], row['pts_ms'])
        proposed = json.loads(result)
        offers['phase'] = set(map(tuple, proposed))
        ensure(len(proposed) == len(offers['phase']) and offers['phase'] <= offers['millisecond'],
               'Unexpected timing proposals')
        yield name, row, trace, accepted, offers


def analyze():
    summary = defaultdict(Counter)
    counts = read(Path(sys.argv[3])) if len(sys.argv) == 4 else None
    checked = set()
    for name, row, trace, accepted, offers in inventory(sys.argv[1]):
        truth = fc.validate_truth(row)
        ensure(accepted <= truth, 'Unexpected baseline error')
        missed = truth-accepted
        stats = Counter(cases=1, targets=len(truth), accepted=len(accepted), missed=len(missed))
        for key, points in offers.items():
            ensure(not (points & accepted), 'Duplicate coordinate')
            stats[key] = len(points & missed)
            stats[key+'_other'] = len(points - truth)
            stats[key+'_cases'] = int(bool(points))
        if counts is not None and offers['phase']:
            checked.add(name)
            total = counts[name]
            ensure(type(total) is int and 0 <= total <= stats['phase'] and stats['phase_other'] == 0,
                   'Unexpected picture count')
            stats.update(picture=total, picture_cases=int(total > 0))
        for kind in ('all', fc.category(row['case'])):
            summary[row['split']+'/'+kind].update(stats)
    for split, eligible, found in [('evaluation', 18354, 10675), ('development', 15365, 9737)]:
        t = summary[split+'/all']
        ensure((t['targets'], t['accepted']) == (eligible, found), 'Check fixed denominators')
    if counts is not None:
        ensure(checked == counts.keys(), 'Mismatched picture inventory')
    return dict(summary)


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3, 4):
        raise SystemExit('usage: hole-budget.py CLOCK_POOL [EXPECTED.json [PICTURE-COUNTS.json]]')
    result = analyze()
    if len(sys.argv) >= 3:
        if len(sys.argv) == 4:
            for label, values in sorted(result.items()):
                if values['phase']:
                    print(label, values.pop('picture'), '/', values['phase'],
                          'from', values.pop('picture_cases'), 'cases')
        ensure(result == read(Path(sys.argv[2])), 'Reach changed')
        print('Verified 386 existing maps. No proposed pair is a score.')
    else:
        print(json.dumps(result, sort_keys=True, indent=2))
