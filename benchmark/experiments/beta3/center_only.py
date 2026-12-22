# SPDX-License-Identifier: LGPL-2.1-or-later
"""Challenge a center-only override without changing any other decision."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adjacent_swap as swap
import isolated_donors as donors
import side_residuals as sides
from isolated_donors import ensure, lines, positions

# Stored signed projections in millionths. The same floor is used in SIDES.md.
FLOOR = 30_000


def flags(y, uv):
    tests = (y[2], y[1], uv[2], uv[1])
    return [int(abs(y[0]) >= FLOOR and all(abs(x) < FLOOR for x in tests[:n]))
            for n in range(1, len(tests) + 1)]


def check(rows, variants):
    sides.verify(rows)
    donors.verify(variants, lines(HERE/'isolated-impact.jsonl'))
    controls = {(spec, i): digests[1] for spec, i, digests, _, _ in swap.comparisons()}
    twins = {(tuple(r['spec']), r['target']) for r in lines(donors.limits.SAVED) if r['identical']}
    unseen = set(controls)
    edits = iter(variants)
    totals = {}
    for r in rows:
        if r['trial'] not in ('all', 'edit'):
            continue
        spec, i = key = (tuple(r['spec']), r['i'])
        ensure(key in controls, 'Missing center')
        label = 'clean'
        if r['trial'] == 'all':
            ensure(key in unseen and controls[key] == r['decoded'], 'Unknown clean trial')
            unseen.remove(key)
        else:
            edit = next(edits)
            ensure((tuple(edit['spec']), edit['target'], edit['decoded'], edit['offset']) ==
                   (spec, i, r['decoded'], r['offset']), 'Different one-percent trial')
            kept = i in positions(edit['result']['pairs'])
            withheld = i in positions(edit['result']['removed'])
            ensure(kept != withheld, 'Incomplete center decision')
            label = 'already_admitted' if kept else 'new_false'
        y, uv = r['y'], r['uv']
        result = flags(y, uv)
        ensure(result == flags([-x for x in y], [-x for x in uv]), 'Order dependence')
        for group in ('all', 'known_twin' if key in twins else 'other'):
            counts = totals.setdefault((group, label), Counter())
            counts.update(dict(zip(('omit_prior', 'center_y', 'omit_prior_uv', 'center_uv'),
                                   result, strict=True)))
            counts.update(trials=1)
    ensure(not unseen and next(edits, None) is None, 'Incomplete comparison')
    return totals


def saved():
    return check(lines(sides.SAVED), lines(HERE/'isolated-v48.jsonl'))


if __name__ == '__main__':
    for group, result in sorted(saved().items()):
        print(*group, dict(result))
