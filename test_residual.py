"""Two-sided motion projection on the blend controls and unseen restart edits.

Place alongside the FFmpeg study tests. Run python3 -B test_residual.py out.json
for the picture-only diagnostic. Optionally pass --baseline CLI --candidate CLI
to separately report changes to the match maps, both input orders. The analysis only
scores added pairs. Neither binary is changed. Requires Python 3.10+, NumPy,
FFmpeg with libx264 and FFV1, and ffprobe.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from test_tail_context import N, Y, cases, decode, edit, encode, matches, tail_scenes, write


def both_maps(baseline, candidate, ref, enc):
    """Optionally cross-check the Rust-backed filter for each map, in both orders."""
    base_ff = os.environ.get('RESIDUAL_FF')
    pause_ff = os.environ.get('RESIDUAL_PAUSE_FF')
    if bool(base_ff) != bool(pause_ff):
        raise ValueError('Set both filter executable paths or neither')
    return (matches(baseline, base_ff, ref, enc, N, N),
            matches(candidate, pause_ff, ref, enc, N, N))


def projection(a, b):
    """Three successive luma planes from each stream, in display order."""
    residual = b[1].astype(np.int64) - a[1]
    scores = []
    for frames in (a, b):
        motion = frames[0].astype(np.int64) - frames[2]
        energy = int(np.sum(motion * motion))
        # Do not promote stationary or low-motion positions.
        if energy < 8**2 * motion.size:
            return None
        scores.append(2 * abs(int(np.sum(residual * motion))) / energy)
    return max(scores)


def probe(a, i, b, j):
    if i < 1 or i+1 >= len(a) or j < 1 or j+1 >= len(b):
        return None
    left = a[i-1:i+2, :Y]
    right = b[j-1:j+2, :Y]
    result = projection(left, right)
    assert result == projection(right, left)
    return result


def residual_cases():
    for name in ('dials', 'slats'):
        for turn in (False, True):
            src = tail_scenes.scene(name, turn)
            for force in (False, True):
                for q in (31, 39):
                    for mix in (0, 5, 15):
                        yield ('grid', name + ('-turn' if turn else '-straight'),
                               src, q, force, mix, 0, 0, 0, -1)
            if not turn:
                for first in (71,72):
                    for length in (1,4):
                        for weight in (5,10,15):
                            yield 'restart',name,src,31,True,15,first,length,weight,-1
    # A matched clean and altered position in each fresh encode, both directions.
    for group, name, src, _, _ in cases():
        if group != 'fixed':
            continue
        for q in (26, 36):
            for step in (-1, 1):
                for weight in (5, 10, 15):
                    yield 'fresh',name,src,q,True,15,73,1,weight,step
    # Retain scene type but vary codec settings and restart direction.
    for name in ('dials', 'slats'):
        src = tail_scenes.scene(name, False)
        for q in (28, 34, 39):
            for step in (-1,1):
                for weight in (5,10,15):
                    yield 'stress',name,src,q,True,15,71,1,weight,step


def run(params, baseline, candidate):
    group,name,src,q,force,mix,first,length,weight,step = params
    pixels, altered = edit(src, mix)
    if length:
        ix = np.arange(first, first+length)
        y = src[ix].astype(int)*(100-weight) + src[ix+step].astype(int)*weight
        pixels[ix] = (y+50)//100
        assert set(map(bytes, src)).isdisjoint(set(map(bytes,pixels[ix])))
        altered = altered.union(ix.tolist())
    truth = {(i,i) for i in range(N) if i not in altered}
    with TemporaryDirectory() as tmp:
        ref, enc = Path(tmp)/'ref.mkv', Path(tmp)/'clip.mkv'
        write(enc,pixels,q,force)
        decoded = decode(enc)

        def item(i,j):
            value = probe(src,i,decoded,j)
            return dict(i=i,j=j,clean=(i,j) in truth,score=value,
                        passed=value is not None and value <= .015)
        positions = (list(range(first-1,first+length)) if length else list(range(69,79)))
        row = dict(group=group,scene=name,crf=q,force=force,mix=mix,first=first,
                   length=length,weight=weight,step=step,probes=[item(i,i) for i in positions])
        if baseline:
            encode(ref, src)
            before,after = both_maps(baseline, candidate, ref, enc)
            row.update(eligible=len(truth),prior=len(before & truth),wrong=len(before-truth),
                       added=[item(i,j) for i,j in sorted(after-before)],
                       removed=[item(i,j) for i,j in sorted(before-after)])
        return row


def summarize(rows):
    counts = {}
    for r in rows:
        c = counts.setdefault(r['group'], Counter())
        c['encodes'] += 1
        for key in ('eligible','prior','wrong'):
            if key in r:
                c[key] += r[key]
        for key in ('probes','added','removed'):
            for sample in r.get(key,[]):
                kind = key + ('_true' if sample['clean'] else '_false')
                c[kind] += 1
                c[kind+'_pass'] += int(sample['passed'])
    return counts


def main():
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report', type=Path)
    p.add_argument('--baseline', type=Path)
    p.add_argument('--candidate', type=Path)
    args = p.parse_args()
    if bool(args.baseline) != bool(args.candidate):
        p.error('Provide both binaries or neither')
    if args.report.exists():
        p.error('Provide a fresh path')
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(lambda params:run(params,args.baseline,args.candidate), residual_cases()))
    totals = summarize(rows)
    with args.report.open('x') as out:
        json.dump(dict(totals=totals,rows=rows),out,indent=2)
        out.write('\n')
    print(json.dumps(totals,indent=2))


if __name__ == '__main__':
    main()
