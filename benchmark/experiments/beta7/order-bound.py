# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure the cost of two strictly forward outputs without touching the benchmark."""
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'beta6'))
import picture
from picture import fc, ensure, m, read


def ledger():
    rows, before = picture.inputs()
    ensure(m.sha(picture.SAVED)=='ac8d9515596d12bf468401ec1e31d52b1e39a04fb225541eab7303c2ee609dcd',
           'Changed ledger')
    saved = read(picture.SAVED)
    picture.verify(rows,before,saved)
    ensure(len(rows)==386,'Changed suite')
    for name,row in rows.items():
        _,fixed = fc.unpack(row,saved['cases'][name])
        yield name,row,fixed


def ordered(points):
    p = sorted(points)
    return all(i<u and j<v for (i,j),(u,v) in zip(p,p[1:]))


def longest(points):
    """Longest chain with increasing indices on both inputs. Each index is unique."""
    tails = []
    for _,j in sorted(points):
        n = bisect_left(tails,j)
        if n==len(tails):
            tails.append(j)
        else:
            tails[n] = j
    return len(tails)


def bound(truth,fixed):
    ensure(fixed<=truth and ordered(fixed),'Earlier pair invalid')
    ensure(len({i for i,j in truth})==len({j for i,j in truth})==len(truth),'Index reuse')
    # Filter out any point crossing a previous success. An optimum in
    # this set can always include all the previous successes.
    allowed = {p for p in truth-fixed if all(
        (p[0]-i)*(p[1]-j)>0 for i,j in fixed)}
    return len(fixed)+longest(allowed)


def limits():
    groups = defaultdict(Counter)
    for name,row,fixed in ledger():
        truth = fc.validate_truth(row)
        limit = bound(truth,fixed)
        swapped = limit<len(truth)
        ensure(limit==longest(truth)==bound({(j,i) for i,j in truth},{(j,i) for i,j in fixed}),
               'Locked or directional cost at '+name)
        if swapped:
            # Independent certificate. The two edges of each crossing
            # cannot both fit. Taking every even left index attains the bound.
            ensure(truth=={(i,i^1) for i in range(120)} and limit==60,'Unexpected crossing')
        ensure(swapped==row['case'].endswith('_wrong'),'Changed field map')
        for key in ('all','crossed' if swapped else 'ordered'):
            groups[row['split'],key].update(cases=1,eligible=len(truth),accepted=len(fixed),
                   empty=int(not fixed and bool(truth)),ceiling=limit,
                   blocked=len(truth)-limit,possible=limit-len(fixed))
    return groups


if __name__=='__main__':
    for label,counts in sorted(limits().items()):
        print(*label,dict(counts))
