"""Exercise the Rust timing diagnostic with real 60/30 Matroska timestamps.

Use the same generated inputs for the unchanged CLI and FFmpeg filter.
No timing suggestion can enter their frame maps or downstream metrics.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from test_tile_cadence import controls
from test_sequence import matches

SCALE = ('split=2[a][b];[a]scale=32:32:flags=area,format=gray[y];'
         '[b]scale=32:32:flags=area,format=yuv444p,extractplanes=u+v[u][v];'
         '[y][u][v]vstack=inputs=3')
SIZE = 256*144*3//2


def fixture(seed):
    """Independent synthetic pans, two moving bars and a patterned disk."""
    y,x = np.indices((144,256),dtype=np.int32)
    rng = np.random.default_rng(seed)
    field = rng.integers(0,135,(181,313),dtype=np.uint8)
    out = []
    for t in range(80):
        u = (x + (seed+1)*t) % 313
        v = (y + (t//3)*(seed%3+1)) % 181
        a = 31 + field[v,u].astype(int)
        disc = (x-((t*3+seed*7)%224+16))**2 + (y-(32+(2*t)%81))**2 < 30**2
        a[disc] = (200-(x[disc]//5%2)*90)
        a[((y+t*2)%95 < 6) | ((x-2*t)%173 < 7)] = 226
        c = np.full((72,128),128,dtype=np.uint8)
        out.append(np.concatenate([a.astype(np.uint8).ravel(), c.ravel(), c.ravel()]))
    return np.array(out)


def data(path, frames, crf, fps):
    subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-filter_threads','1',
        '-f','rawvideo','-s','256x144','-pix_fmt','yuv420p','-r',str(fps),'-i','-',
        '-c:v','libx264','-crf',str(crf),'-preset','veryfast','-threads','1',
        '-fps_mode','passthrough',path],input=frames.tobytes(),check=True,timeout=60)
    pts = json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v',
        '-show_entries','frame=pts:stream=time_base','-of','json',path],timeout=60))
    assert pts['streams'][0]['time_base']=='1/1000'
    ticks = [f['pts'] for f in pts['frames']]
    assert ticks == [round(i*1000/fps) for i in range(len(frames))]
    raw = subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1',
        '-filter_threads','1','-i',path,'-vf',SCALE,'-threads','1','-pix_fmt','gray',
        '-fps_mode','passthrough','-f','rawvideo','-'],timeout=60)
    assert len(raw)==3072*len(frames)
    return [struct.pack('<q',tick*1000)+raw[i*3072:(i+1)*3072] for i,tick in enumerate(ticks)]


def phases(binary, left, right):
    assert len(left)==2*len(right)
    packed = b''.join(left[2*j]+left[2*j+1]+r for j,r in enumerate(right))
    def run(raw, reverse):
        args = [binary,'--reverse'] if reverse else [binary]
        out = subprocess.check_output(args,input=raw,timeout=30)
        return [tuple(map(int,l.split())) for l in out.splitlines()]
    decisions = run(packed,False)
    assert decisions == run(packed,True)
    assert [j for j,k,h in decisions] == list(range(4,len(right)-4))
    assert all(k in (-1,0,1) and h in (-1,k) for j,k,h in decisions)
    # A future tail cannot alter an emitted center.
    assert run(packed[:24*3*(8+3072)],False)==decisions[:16]
    return ({(2*j+k,j) for j,k,h in decisions if k>=0},
            {(2*j+h,j) for j,k,h in decisions if h>=0})


def evaluate(args, case):
    group,name,src,other,q = case
    assert src.shape==other.shape==(80,SIZE) and len(set(map(bytes,src)))==80
    rows = []
    with TemporaryDirectory() as folder:
        d = Path(folder)
        fast = d/'fast.mkv'
        a = data(fast,src,23,60)
        for mode in ('even','odd','switch','single','all','unrelated','clock'):
            ids = 2*np.arange(40) + (np.arange(40)>=20 if mode=='switch' else int(mode=='odd'))
            pixels = src[ids].copy()
            altered = set()
            if mode=='unrelated':
                pixels = other[::2].copy()
                altered = set(range(40))
            elif mode in ('single','all'):
                altered = {20} if mode=='single' else set(range(40))
                for j in altered:
                    i = ids[j]
                    pixels[j] = (95*src[i].astype(int)+5*src[i+1].astype(int)+50)//100
            assert not set(map(bytes,src)).intersection(bytes(pixels[j]) for j in altered)
            slow = d/(mode+'.mkv')
            b = data(slow,pixels,q,24 if mode=='clock' else 30)
            exact = {(int(i),j) for j,i in enumerate(ids) if j not in altered}
            timing = set() if mode in ('unrelated','clock') else {(int(i),j) for j,i in enumerate(ids)}
            baseline = matches(args.cli,args.ff,fast,slow,80,40)
            proposed, checked = phases(args.probe,a,b)
            assert checked <= proposed
            rows.append(dict(group=group,scene=name,mode=mode,crf=q,
                exact=len(exact),matched=len(exact & baseline),wrong=len(baseline-exact),
                timing=len(timing),located=len(proposed & timing),off_time=len(proposed-timing),
                on_modified=sum(j in altered for i,j in proposed & timing),
                kept=len(checked & timing),errors=len(checked-timing),
                lost=len((proposed-checked) & timing),
                kept_modified=sum(j in altered for i,j in checked & timing),
                proposed=sorted(proposed),checked=sorted(checked)))
    return rows


def cases():
    fixed = [(n,s) for n,s,k,_,q in controls() if k=='even' and q==27
             and n in ('slats','dials','courtyard','canopy')]
    fresh = [(f'pan-{i}',fixture(i)) for i in (2,5,9)]
    holdout = [(n+'-reverse',s[::-1].copy()) for n,s,k,_,q in controls() if k=='even' and q==27
               and n in ('sorter','weave','glider')]
    assert len(fixed)==4 and len(holdout)==3
    for group, items in (('fixed',fixed),('fresh',fresh),('holdout',holdout)):
        for i,(name,src) in enumerate(items):
            for q in ((30,39) if group=='holdout' else (27,36)):
                yield group,name,src,items[(i+1)%len(items)][1],q


def summarize(rows):
    totals = {}
    for row in rows:
        key = row['group']+'_'+row['mode']
        t = totals.setdefault(key,dict(clips=0))
        t['clips'] += 1
        for k in ('exact','matched','wrong','timing','located','off_time','on_modified','kept','errors','lost','kept_modified'):
            t[k] = t.get(k,0) + row[k]
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cli','ff','probe','report'):
        p.add_argument(key,type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh report path')
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = [r for batch in pool.map(lambda c:evaluate(args,c),cases()) for r in batch]
    totals = summarize(rows)
    with args.report.open('x') as out:
        json.dump(dict(totals=totals,rows=rows),out,indent=2)
        out.write('\n')
    print(json.dumps(totals,indent=2))


if __name__=='__main__':
    main()
