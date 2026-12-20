"""Check fractional mixtures near a conservative motion-projection cutoff.

Run in the same directory as test_residual.py with the same dependencies,
passing the two CLI paths and a fresh JSON output filename. These are tiny
but genuine edits. Every edit must alter the uncompressed luma samples.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import numpy as np
from test_residual import N, Y, probe, edit, encode, decode, write, both_maps, tail_scenes, summarize


def variations():
    for name in ('dials','slats'):
        src = tail_scenes.scene(name, False)
        for f in (71,72):
            for direction in (-1,1):
                for permille in (4,5,6,7,8,9,11,13,15,18):
                    yield name,src,f,direction,permille


def run_limit(args, params):
    name, src, i, step, weight = params
    y, altered = edit(src, 15)
    v = (1000-weight)*src[i].astype(int) + weight*src[i+step].astype(int)
    y[i] = (v+500)//1000
    pixels = int(np.count_nonzero(y[i,:Y] != src[i,:Y]))
    if not pixels:
        return None
    assert bytes(y[i]) not in set(map(bytes,src))
    truth = {(j,j) for j in range(N) if j not in altered and j != i}
    with TemporaryDirectory() as t:
        ref,enc = Path(t)/'ref.mkv',Path(t)/'test.mkv'
        write(enc,y,31,True)
        decoded = decode(enc)
        encode(ref,src)
        before,after = both_maps(args.baseline, args.candidate, ref, enc)
        def item(a,b):
            score = probe(src,a,decoded,b)
            return dict(i=a,j=b,clean=(a,b) in truth,score=score,
                        passed=score is not None and score <= .0025)
        return dict(group='fine',scene=name,first=i,step=step,permille=weight,pixels=pixels,
                    eligible=len(truth),prior=len(before&truth),wrong=len(before-truth),probes=[item(i,i)],
                    added=[item(a,b) for a,b in sorted(after-before)],
                    removed=[item(a,b) for a,b in sorted(before-after)])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','candidate','report'):
        p.add_argument(name,type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh path')
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(filter(None,pool.map(lambda x: run_limit(args,x), variations())))
    totals = summarize(rows)
    with args.report.open('x') as out:
        json.dump(dict(totals=totals,rows=rows),out,indent=2)
        out.write('\n')
    print(json.dumps(totals,indent=2))
