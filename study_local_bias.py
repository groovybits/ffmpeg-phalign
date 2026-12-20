"""Estimate temporal bias on a known diagonal with independently encoded controls.

This diagnostic uses 128 x 72 luma. It never runs the Rust matcher or
uses the edit labels while detecting blends. Only the scorer receives labels.
"""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import test_detail as fixture
from test_paired_zoom import encode


def decode(path):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-nostdin', '-threads', '1',
                                   '-filter_threads', '1', '-i', path, '-pix_fmt', 'yuv420p',
                                   '-f', 'rawvideo', '-threads', '1', '-'], timeout=60)
    return np.frombuffer(raw, np.uint8).reshape(fixture.COUNT, -1)


def planes(frames, k):
    h,w=fixture.H,fixture.W
    y=frames[:,:h*w]
    return y.reshape(len(y),h//k,k,w//k,k).mean(axis=(2,4))


def measure(x, y):
    v=(x[2:]-x[:-2]+y[2:]-y[:-2])/4
    r=y[1:-1]-x[1:-1]
    v-=v.mean(axis=(1,2),keepdims=True)
    r-=r.mean(axis=(1,2),keepdims=True)
    vv=(v*v).mean(axis=(1,2))
    rr=(r*r).mean(axis=(1,2))
    vr=(v*r).mean(axis=(1,2))
    return np.pad(np.stack([vr/np.maximum(1,vv),vr/np.maximum(1,np.sqrt(vv*rr)),np.sqrt(vv)]),
                  ((0,0),(1,1)))


def vote(data):
    # Caller must supply a continuous, same-rate diagonal. No labels used.
    shift,cc,motion=data
    hit=np.zeros(len(shift),bool)
    for i in range(9,len(shift)-9):
        sign=np.sign(shift[i])
        p=shift[i-8:i+9]*sign
        c=cc[i-8:i+9]*sign
        hit[i]=(motion[i]>=3 and p[8]>=.02 and np.sum(p>0)>=12 and np.median(p)>=.065
                and np.median(c)>=.04 and np.median(p[:8])>=.05 and np.median(p[9:])>=.05)
    return hit


def arm(src, first, stop, direction):
    # A constant 15 percent of the next or previous picture.
    dst=src.copy()
    ids=np.arange(first,stop)
    dst[ids]=(src[ids].astype('int32')*85+src[ids+direction].astype('int32')*15+50)//100
    lookup={f.tobytes():i for i,f in enumerate(src)}
    assert len(lookup)==len(src)
    assert [lookup.get(f.tobytes()) for f in dst]==[None if first<=i<stop else i for i in range(len(src))]
    return dst


def calibrated(data):
    score = data[0]
    marked=vote(data)
    for i in np.flatnonzero(marked):
        sign=np.sign(score[i])
        # Equal weight to each flank. Leave a guard interval on both sides.
        before=score[max(1,i-26):max(1,i-12)]
        after=score[i+13:min(len(score)-1,i+27)]
        if min(len(before),len(after))<4:
            marked[i]=False
            continue
        bias=max(0,np.median(before*sign),np.median(after*sign))
        local=np.median(score[i-8:i+9]*sign)
        marked[i]=(local-bias>=.06)
    return marked


def batch(root):
    cases=[('development',29,52,1,(27,39)),('followup',17,40,-1,(32,42)),
           ('shifted',37,60,1,(34,41))]
    for scene in ['zoom','spiral','weave','shapes']:
        src=fixture.challenge(scene) if scene in ('zoom','spiral') else fixture.render(scene)
        a=planes(src,2)
        for group,start,end,direction,levels in cases:
            dst=arm(src,start,end,direction)
            for crf in levels:
                marks={}
                for kind,frames in [('clean',src),('mixed',dst)]:
                    path=root/f'{scene}-{group}-{crf}-{kind}.mkv'
                    encode(path,frames,crf)
                    b=planes(decode(path),2)
                    ab=measure(a,b)
                    ba=measure(b,a)
                    for mode,fn in [('raw',vote),('calibrated',calibrated)]:
                        hits=fn(ab)
                        assert np.array_equal(hits,fn(ba))
                        marks[mode,kind]=set(map(int,np.flatnonzero(hits)))
                for mode in ('raw','calibrated'):
                    mixed=marks[mode,'mixed']
                    control=marks[mode,'clean']
                    target=set(range(start,end))
                    yield dict(group=group,scene=scene,crf=crf,mode=mode,first=start,last=end-1,
                               direction=direction,hit=sorted(mixed&target),
                               control=sorted(control&target),control_outside=sorted(control-target),
                               damage=sorted(mixed-target))


def summary(rows, mode):
    chosen = [r for r in rows if r['mode'] == mode]
    # Restrict both rules to the same positions with full flanks.
    support = set(range(17, 63))
    targets = [set(range(r['first'], r['last']+1)) for r in chosen]
    assert all(t <= support for t in targets)
    positives = sum(len(t) for t in targets)
    negatives = len(chosen) * len(support)
    return dict(mixed=positives, flagged=sum(len(r['hit']) for r in chosen),
                clean=negatives, false_control=sum(
                    len((set(r['control']) | set(r['control_outside'])) & support)
                    for r in chosen),
                outside_mix=negatives-positives,
                false_outside=sum(len(set(r['damage']) & support) for r in chosen))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 study_local_bias.py new-results.json')
    out = Path(sys.argv[1])
    if out.exists():
        raise SystemExit('Provide a fresh output filename')
    with TemporaryDirectory(dir=out.parent) as root:
        rows = list(batch(Path(root)))
    totals = {m: summary(rows, m) for m in ('raw', 'calibrated')}
    result = dict(frames=80, generated=True, known_diagonal=True, known_boundaries=False,
                  ffmpeg=subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0],
                  common_support_inclusive=[17, 62], totals=totals, rows=rows)
    with out.open('x') as fp:
        json.dump(result, fp, indent=2)
        fp.write('\n')
    print(totals)
