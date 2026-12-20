"""Challenge a fixed projection threshold using additional blend strengths and horizontal mirroring.

Place alongside test_residual.py and its dependencies and provide the baseline
and rejected pause build plus a fresh JSON path. Keep the first 24 cases separate
from the mirrored controls. No changes to the tested matchers.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import numpy as np
from test_residual import run, summarize, tail_scenes, N, Y


def variations():
    for name in ('dials','slats'):
        src = tail_scenes.scene(name, False)
        for f in (71,72):
            for weight in (1,2,3,4,6,8):
                yield 'weak',name,src,31,True,15,f,1,weight,-1
        flipped = np.hstack([plane.reshape(N,-1,w)[:,:,::-1].reshape(N,-1)
                             for plane,w in ((src[:,:Y],256),(src[:,Y:],128))])
        for f in (71,72):
            for length in (1,4):
                for weight in (5,10,15):
                    yield 'mirror',name,flipped,31,True,15,f,length,weight,-1


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','candidate','report'):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh path')
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda params:run(params,args.baseline,args.candidate), variations()))
    totals = summarize(rows)
    with args.report.open('x') as out:
        json.dump(dict(totals=totals,rows=rows),out,indent=2)
        out.write('\n')
    print(json.dumps(totals,indent=2))
