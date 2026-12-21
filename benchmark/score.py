# SPDX-License-Identifier: LGPL-2.1-or-later
"""Score against the edit list, never the other program's answer."""
from bisect import bisect_left
from collections import Counter


def ceiling(pairs):
    """Longest strictly increasing chain in delivered order."""
    ends = []
    for i, j in sorted(pairs, key=lambda p: p[1]):
        k = bisect_left(ends, i)
        if k == len(ends):
            ends.append(i)
        else:
            ends[k] = i
    return len(ends)


def score(ref, truth, pairs, boundary=None):
    copies = Counter(ref)
    uses = Counter(g[0] for g in truth if len(g) == 1)
    eligible = {(g[0], j) for j, g in enumerate(truth)
                if len(g) == 1 and copies[ref[g[0]]] == uses[g[0]] == 1}
    good = eligible.intersection(pairs)
    counts = dict(eligible=len(eligible), ceiling=ceiling(eligible), correct=len(good),
                  accepted=len(pairs), no_pairs=int(not pairs), wrong_time=0, one_off=0,
                  ambiguous=0, repeated_on_time=0, mixed=sum(len(g) > 1 for g in truth),
                  mixed_accepted=0, foreign=truth.count([]), foreign_accepted=0,
                  instants=len(uses), instants_found=0)
    found = set()
    for i, j in pairs:
        g = truth[j]
        if not g:
            counts["foreign_accepted"] += 1
        elif len(g) > 1:
            counts["mixed_accepted"] += 1
        elif i == g[0]:
            found.add(i)
            if (i, j) not in good:
                counts["repeated_on_time"] += 1
        elif ref[i] == ref[g[0]]:
            counts["ambiguous"] += 1
        else:
            counts["wrong_time"] += 1
            counts["one_off"] += int(abs(i-g[0]) == 1)
    counts["instants_found"] = len(found)
    if boundary is not None:
        hits = {j for i, j in good}
        counts["relock"] = next((k-boundary for k in range(boundary, len(truth)-2)
                                 if {k, k+1, k+2} <= hits), None)
    return counts, good


def paired(ref, truth, maps, boundary=None):
    result, good = {}, {}
    for profile, pairs in maps.items():
        result[profile], good[profile] = score(ref, truth, pairs, boundary)
    if len(maps) == 2:
        a, b = good["beta2"], good["regional"]
        unsafe_a = set(maps["beta2"]) - a
        unsafe_b = set(maps["regional"]) - b
        result["delta"] = dict(gained=len(b-a), lost=len(a-b),
                               added_other=len(unsafe_b-unsafe_a),
                               removed_other=len(unsafe_a-unsafe_b))
    return result
