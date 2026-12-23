# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check ordering bounds and adversarial examples independently of the fixed suite."""
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import runpy

import numpy as np

f = runpy.run_path(str(Path(__file__).with_name('field-swap.py')))
audit, ensure = f['audit'],f['ensure']


def brute():
    trials = 0
    for n in range(1,6):
        for perm in permutations(range(n)):
            base = set(enumerate(perm))
            def compatible(points):
                return all((u-i)*(v-j)>0 for i,j in points for u,v in points if i!=u)
            sets = [{(i,j) for i,j in base if (mask>>i)&1} for mask in range(1<<n)]
            ordered = [p for p in sets if compatible(p)]
            for fixed in ordered:
                answer = max(len(p) for p in ordered if fixed<=p)
                ensure(answer==audit['bound'](base,fixed),'Wrong order limit')
                trials += 1
    return trials


def fixture(n=20):
    frames = np.full((n,256*144*3//2),128,dtype=np.uint8)
    raw = frames[:,:256*144].reshape(n,144,256)
    y,x = np.mgrid[:144,:256]
    for i in range(n):
        raw[i] = 24+(x*7+y*11+i*13)%208
    return frames


def independent(x,y):
    # Slow direct computation, without the diagonal band representation.
    def views(frame):
        plane = frame[:256*144].reshape(144,256).astype(np.int16)
        return [r[:,a:b] for r in np.split(plane,3)
                for a,b in ((0,85),(85,171),(171,256))]+[plane]
    aa,bb = (list(map(views,deck)) for deck in (x,y))
    d = {(i,j):np.array([np.abs(a-b).sum() for a,b in zip(A,B,strict=True)])
         for i,A in enumerate(aa) for j,B in enumerate(bb) if abs(i-j)<=2}
    wins = {(i,j):np.all([v<r for (a,b),r in d.items() if (a==i) != (b==j)],axis=0)
            for (i,j),v in d.items() if abs(i-j)==1}
    result = {}
    for i in range(len(x)-1):
        u,v = (i,i+1),(i+1,i)
        w = wins[u]&wins[v]
        bits = set(map(int,np.flatnonzero(w[:9])))
        if w[9] and any(abs(a//3-b//3)+abs(a%3-b%3)>1 for a in bits for b in bits):
            result[i] = [sum(2**b for b in bits),int(d[u][-1]),int(d[v][-1])]
    return result


def resume(x,y):
    # Exercise both the cold and warm checkpoint paths. Include indices
    # above 9 to catch numeric-versus-string key ordering differences.
    pts = [list(range(0,len(x)*20,20))]*2
    row = dict(split='development',pts_ms=pts,decoded_sha256=['a','b'])
    body = f['run'].__globals__
    with TemporaryDirectory() as path, patch.dict(audit,ledger=lambda:[('fixture',row,set())]):
        args = SimpleNamespace(checkpoints=Path(path),stop_file=None)
        with patch.dict(body,generate=lambda *args:[x.tobytes(),y.tobytes()]):
            first = f['run'](args)
        ensure('10' in first['fixture'],'Short fixture')
        def changed(*args):
            raise AssertionError('Ignored saved checkpoint')
        with patch.dict(body,generate=changed):
            ensure(f['run'](args)==first,'Changed checkpoint')


def controls():
    source = fixture()
    pairs = source[np.arange(len(source))^1]
    later = source.copy()
    later[1:-1] = source[1:-1][np.arange(len(source)-2)^1]
    def run(x,y,fixed=frozenset()):
        evidence = f['witnesses'](f['distances'](x.tobytes(),y.tobytes()))
        ensure(independent(x,y)==evidence,'Different direct and banded costs')
        events,addition = f['propose'](evidence,fixed)
        reverse = f['witnesses'](f['distances'](y.tobytes(),x.tobytes()))
        flip = lambda p: {(j,i) for i,j in p}
        ensure((flip(events),flip(addition))==f['propose'](reverse,flip(fixed)),'Order matters')
        return events,addition

    full = {(i,i^1) for i in range(20)}
    # Identical costs cannot select which member to send to two forward outputs.
    ensure(run(source,pairs)==(full,set()),'Tied choices')
    ensure(run(source,later)==({(i,1+((i-1)^1)) for i in range(1,19)},set()),'Second phase')
    altered = pairs.copy()
    altered[::2,:256*144] += 1
    resume(source,altered)
    kept = {(1,0),(5,4)}
    hints,add = run(source,altered,kept)
    ensure(hints==full and len(add)==8 and add<full and not add&kept,'Kept locks')
    ensure(run(source,source)==(set(),set()),'Original')
    held = np.repeat(source[::2],2,axis=0)
    ensure(run(held,held)==(set(),set()),'Equal neighbors')
    short = source.copy()
    short[4:8] = altered[4:8]
    ensure(run(source,short)==(set(),set()),'Short run')
    ts = list(range(0,400,20))
    ensure(f['eligible']([ts,[x+100 for x in ts]]) and
           not f['eligible']([ts,ts[:-1]]) and
           not f['eligible']([ts,ts[:8]+[x+20 for x in ts[8:]]]),'Time check')
    # Reuse the same swapped luma while changing all chroma on the second deck.
    color = altered.copy()
    color[:,256*144:] = 208
    # Separate still backgrounds with the only moving detail on a shared strip.
    a,b = source.copy(),altered.copy()
    a[:,:256*124] = 48
    b[:,:256*124] = 188
    # A picture can be repeated outside the local search and still win nearby.
    repeat = np.concatenate((source,source))
    again = np.concatenate((altered,altered))
    for label,x,y in [('different chroma',source,color),('shared strip',a,b),
                      ('repeated run',repeat,again)]:
        events,added = run(x,y)
        print(label,len(events),'timing hints and',len(added),'ordered proposals')


if __name__=='__main__':
    print(brute(),'exhaustive locked-map checks')
    controls()
