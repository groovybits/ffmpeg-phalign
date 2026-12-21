# SPDX-License-Identifier: LGPL-2.1-or-later
"""Review accepted splice endpoints without changing either matcher."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import audit
from audit import bench, m, ensure


def luma(path, height):
    raw = m.ff('-i', path, '-map', '0:v:0', '-fps_mode', 'passthrough', '-threads', '1',
               '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-')
    return np.frombuffer(raw, np.uint8).reshape(-1, height*3//2, 704)[:, :height]


def align(frame):
    # Known fixture geometry. Convert the full deck to the centered active area.
    w = frame.shape[1]
    den, margin = 16*w, round(16*w*8/720)
    x = np.arange(w)
    left, frac = np.divmod(x*den + (w-1-2*x)*margin, den)
    return ((frame[:, left]*(den-frac) + frame[:, left+1]*frac + den//2)//den).astype(float)


def terms(moment, count):
    """Estimate fractions from jointly centered temporal differences."""
    a = moment.copy()
    for i in range(len(a)-1):
        if a[i,i] <= moment[i,i]*1e-6 or (i >= 9 and a[i,i] < 256*moment[0,0]):
            return None
        a[i+1:,i:] -= a[i+1:,i:i+1] * (a[i,i:]/a[i,i])
    result = np.linalg.solve(a[-count-1:-1, -count-1:-1], 2*a[-count-1:-1,-1])
    return result.tolist()


def fit(x, y, intact, across, deleted, counts):
    # Same two spatial radii and detail mask as the research boundary test.
    z = x+y
    mid = np.s_[2:-2,2:-2]
    c = z[mid]
    dx = z[2:-2,3:-1] - z[2:-2,1:-3]
    dy = z[3:-1,2:-2] - z[1:-3,2:-2]
    xx = z[2:-2,3:-1] + z[2:-2,1:-3] - 2*c
    lap = xx + z[3:-1,2:-2] + z[1:-3,2:-2] - 2*c
    detail = abs(dx)+abs(dy)+2*abs(lap) >= 96
    quads = [q for block in np.split(detail, 2) for q in np.split(block, 2, axis=1)]
    if counts is not None:
        counts.extend(int(q.sum()) for q in quads)
        if min(detail.sum(), detail.size-detail.sum()) < 8192:
            return None
    elif any(min(q.sum(), q.size-q.sum()) < 8192 for q in quads):
        return None
    cols = [np.ones_like(c), c, dx, dy, dx*np.linspace(-1, 1, z.shape[1])[2:-2], lap, xx,
            z[2:-2,4:]+z[2:-2,:-4]-2*c, z[4:,2:-2]+z[:-4,2:-2]-2*c,
            intact[mid]-c, across[mid]-c, 2*deleted[mid]-c, y[mid]-x[mid]]
    moments = [np.zeros((13,13)), np.zeros((13,13))]
    for begin in range(0, len(c), 12):
        rows = slice(begin, begin+12)
        data = np.column_stack([v[rows].ravel() for v in cols])
        for target, part in zip(moments, (data, data[detail[rows].ravel()])):
            target += part.T @ part
    return [terms(mat, 3) for mat in moments]


def review(a, b, pairs, *, pooled=False):
    if len(a) < len(b):
        return review(b, a, [(j,i) for i,j in pairs], pooled=pooled)
    gap = len(a)-len(b)
    # Require a single step between two supported diagonals. Neither endpoint
    # needs to have an accepted neighbor immediately across the step.
    offsets = [i-j for i,j in pairs]
    n = offsets.count(0)
    if not gap or min(n,len(pairs)-n) < 2 or offsets != [0]*n+[gap]*(len(pairs)-n):
        return []
    if pairs[n][1] - pairs[n-1][1] > 6:
        return []
    out = []
    for (i,j), d in ((pairs[n-1], 1), (pairs[n], -1)):
        other = i+d*(gap+1)
        if not (0 < j < len(b)-1 and 0 < i < len(a)-1 and 0 <= other < len(a)):
            continue
        far, missing = align(a[other]), align(a[i+d])
        near = b[j+d].astype(float)
        if 4*np.mean((far-near)**2) >= np.mean((missing-near)**2):
            continue
        counts = [] if pooled else None
        values = fit(align(a[i]), b[j].astype(float), align(a[i-d])+b[j-d],
                     far+near, missing, counts)
        if not values or None in values:
            if pooled:
                out.append(dict(pair=[i,j], detail=counts, flag=False, ppm=None))
            continue
        flag = all(cross > max(.005, 2*abs(same), 2*abs(lost))
                   for same,cross,lost in values)
        out.append(dict(pair=[i,j], flag=flag,
                        ppm=[[round(t*1e6) for t in v] for v in values]))
        if pooled:
            out[-1]["detail"] = counts
    return out


def evaluate(tmp, source, spec, row, *, pooled=False):
    name, paths, streams, gold = audit.assemble(tmp, source, spec)
    ensure(name == row['name'] and row['streams'] == [s['sha256'] for s in streams],
           'Recreate audit with the same FFmpeg before review')
    a,b = [luma(path, spec[1]) for path in paths]
    ensure([len(a),len(b)] == [s['frames'] for s in streams], 'Unexpected decoded length')
    pairs = [tuple(p) for p in row['accepted']]
    ensure(len(pairs) == len(set(pairs)) and set(pairs)-gold == set(map(tuple,row['existing_other']))
           and len(gold) == row['eligible'] and len(set(pairs)&gold) == row['correct'],
           'Audit map disagrees with lineage')
    found = review(a, b, pairs, pooled=pooled)
    ensure(found == review(b, a, [(j,i) for i,j in pairs], pooled=pooled), 'Asymmetric review')
    flags = {tuple(r['pair']) for r in found if r['flag']}
    ensure(flags <= set(pairs), 'Review cannot introduce pairs')
    return dict(name=name, tested=found, flagged_errors=sorted(flags-gold),
                lost=sorted(flags&gold), remaining=sorted(set(pairs)-gold-flags))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--audit', type=Path, required=True)
    ap.add_argument('--cache', type=Path)
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    report = json.loads(args.audit.read_text())
    ensure(report['scope'] == 'CLI and FFmpeg in both orders', 'Missing paired audit')
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        source = m.source(bench.BY_ID['bus'], args.cache, root, args.offline, floor).resolve()
        for spec,row in zip(audit.cases(), report['cases'], strict=True):
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as td:
                result = evaluate(Path(td), source, spec, row)
            print(json.dumps(result, separators=(',',':')), flush=True)
            rows.append(result)
    bench.put(args.out, dict(audit_sha256=m.sha(args.audit), cases=rows))


if __name__ == '__main__':
    main()
