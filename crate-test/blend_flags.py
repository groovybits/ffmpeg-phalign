# SPDX-License-Identifier: LGPL-2.1-or-later
"""Research flags only. Input is one observation from blend_triplet.rs."""
from math import isfinite


def echo(v, strict):
    # Examine A toward B in each direction, then B toward A.
    for k, sign in enumerate((-1, 1, 1, -1)):
        start = 61 + k*20
        rows = [v[p:p+5] for p in range(start, start+20, 5)]
        count, slope, corr, _, direct_corr = rows[-1]
        centers = rows[:3]
        if (count < 24 or slope < .02 or min(corr, direct_corr) < .4
                or any(r[0] < 8 or r[2] < .2 for r in centers)):
            continue
        # Test for specifically faint echoes. A large step can be residual
        # motion immediately after a transition. Require the direction to
        # agree with the independent motion fit at all three centers.
        if strict and (any(max(abs(r[1]), abs(r[3])) > .125 for r in centers)
                       or min(sign*v[i] for i in (11, 18, 25)) < .2):
            continue
        return True
    return False


def flags(v):
    assert len(v) == 165 and all(map(isfinite, v))
    active, noise = v[30], max(v[6:9])
    result = {}
    # Scores are in decoded 8-bit sample units. Lower the chroma
    # threshold only on sparse motion. All three variants use the
    # same veto on unchanging differences.
    for plane, base in [('Y', 49), ('Cb', 141), ('Cr', 153)]:
        for mode, offset in [('center', 0), ('fixed', 4), ('near', 8)]:
            p = base + offset
            score, _, x, y = v[p:p+4]
            if plane == 'Y':
                hit = active <= 360 and noise < 3.5 and score >= 32
            else:
                hit = score >= (22 if active <= 3600 else 26)
            if hit:
                result[plane, mode] = int(x), int(y)

    if (active >= 100 and noise < 4 and abs(v[32]) > .25
            and v[35] > .375 and max(abs(v[33]), abs(v[34])) >= .2):
        result['fit', 'near'] = None
    if 100 <= active <= 360 and noise < 3.5 and abs(v[32]) >= .2:
        if echo(v, False):
            result['loose', 'trial'] = None
        if echo(v, True):
            result['weak', 'near'] = None
    return result


def centered(v):
    """Second experiment. Insist on evidence at the candidate itself."""
    result = flags(v)
    # Share the noise ceiling with the weak branch. Demand agreement with
    # the center's direction and explain half its residual on active patches.
    if (max(v[6:9]) >= 3.5 or v[18]*v[32] <= 0 or abs(v[18]) < .2 or v[21] < .5):
        result.pop(('fit', 'near'), None)
    if min(v[21], v[35]) < .2:
        result.pop(('weak', 'near'), None)
    return result
