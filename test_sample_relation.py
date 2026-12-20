"""Generate lossless rate and depth changes plus ambiguous and lossy controls."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from audit_cadence import inspect, infer

W,H=128,72


def source(n):
    y,x=np.indices((H,W))
    frames=[]
    for k in range(n):
        plane=64+((x*7+y*5+k*13)%855)
        plane[(x-((3*k+8)%112))**2+(y-35)**2<13**2]=916
        c=220+((x[::2,::2]+k*9)%448)
        frames.append(np.concatenate([plane.ravel(),c.ravel(),(1023-c).ravel()]))
    return np.array(frames,dtype='<u2')


def save(path,frames,fps,lossy=False):
    fmt='yuv420p10le' if frames.dtype.itemsize==2 else 'yuv420p'
    codec=['libx264','-crf','30','-preset','veryfast'] if lossy else ['ffv1']
    subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt',fmt,
        '-s',f'{W}x{H}','-r',str(fps),'-i','-','-threads','1','-c:v',*codec,
        '-color_range','tv','-fps_mode','passthrough',path],
        input=frames.tobytes(),timeout=60,check=True)


def links(doc):
    result=set()
    for row in doc['rows']:
        for i in ([row['source']] if 'source' in row else row.get('candidates',[])):
            result.add((i,row['output']))
    return result


def trial(folder,probe,name,a,b,fa,fb,lossy=False):
    left,right=folder/(name+'-source.mkv'),folder/(name+'-output.mkv')
    save(left,a,fa)
    save(right,b,fb,lossy)
    doc=inspect(left,right,probe)
    reverse=inspect(right,left,probe)
    assert links(doc)=={(j,i) for i,j in links(reverse)}
    for side,n,rate,depth in (('source',len(a),fa,a.dtype.itemsize),('output',len(b),fb,b.dtype.itemsize)):
        assert doc[side]['pts']==[(i*2000+rate)//(2*rate) for i in range(n)]
        assert doc[side]['depth']==(8 if depth==1 else 10)
    return doc


def actual_conversion(folder,probe,name,a,clock):
    # Ground truth comes from a separate rate-only decode at the original depth.
    # Never use the proposed cycle, proximity or a hash to label a frame.
    src=folder/(name+'-source.mkv')
    dst=folder/(name+'-output.mkv')
    save(src,a,60)
    command=['ffmpeg','-nostdin','-v','error','-n','-threads','1','-i',src,
             '-filter_threads','1','-vf']
    raw=subprocess.check_output([*command,clock,'-threads','1','-fps_mode','passthrough',
                                 '-pix_fmt','yuv420p10le','-f','rawvideo','-'],timeout=60)
    pictures=np.frombuffer(raw,dtype='<u2').reshape(-1,a.shape[1])
    lookup={row.tobytes():i for i,row in enumerate(a)}
    assert len(lookup)==len(a)
    expected=[lookup[row.tobytes()] for row in pictures]
    assert len(expected)==60 and len(set(expected))==60
    subprocess.run([*command,clock+',format=yuv420p','-threads','1','-c:v','ffv1',
                    '-fps_mode','passthrough',dst],timeout=60,check=True)
    doc=inspect(src,dst,probe)
    assert [r.get('source') for r in doc['rows']]==expected
    assert all(r['relation']=='grid-2x2' for r in doc['rows'])
    assert links(doc)=={(j,i) for i,j in links(inspect(dst,src,probe))}
    missing=sorted(set(range(expected[0],expected[-1]+1))-set(expected))
    assert [s['source'] for s in doc['skipped_in_map']]==missing
    return doc


def conversions(folder,probe):
    clock='fps=30'
    baseline=actual_conversion(folder,probe,'native',source(120),clock)
    assert baseline['cadence']['offset_cycle']==[0,0,1]
    noise=np.random.default_rng(733).integers(64,941,(120,W*H*3//2),dtype='<u2')
    check=actual_conversion(folder,probe,'noise',noise,clock)
    assert check['cadence']['offset_cycle']==[0,0,1]
    exact=actual_conversion(folder,probe,'rational',noise,'settb=1/60,setpts=N,fps=30')
    assert exact['cadence']['offset_min']==exact['cadence']['offset_max']==0
    # Hide one unique link in each part of the cycle. A timing hint must not
    # change sample evidence. A conflicting observation cancels the cycle.
    for j in (15,16,17):
        observations={r['output']:{r['source']} for r in check['rows'] if r['output']!=j}
        cadence,hints,_=infer(check['source'],check['output'],observations)
        assert cadence['offset_cycle']==[0,0,1]
        assert hints=={j:check['rows'][j]['source']}
        observations[j]={check['rows'][j]['source']+1}
        assert infer(check['source'],check['output'],observations)[0] is None
    raw=subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',folder/'noise-output.mkv',
                                 '-threads','1','-fps_mode','passthrough','-pix_fmt','yuv420p',
                                 '-f','rawvideo','-'],timeout=60)
    changed=np.frombuffer(raw,dtype='u1').reshape(60,-1).copy()
    for j,sample in ((15,0),(25,W*H),(35,-1)):
        changed[j,sample]^=1
    damaged=trial(folder,probe,'damaged',noise,changed,60,30)
    assert [(r['output'],r.get('timing_only')) for r in damaged['rows']
            if r['relation']=='unresolved']==[(15,30),(25,50),(35,71)]
    assert len(links(damaged))==57
    return {'native':baseline,'noise':check,'rational':exact,'damaged':damaged}


def run(folder,probe):
    tests={}
    for fa,fb,phase,method in [(60,30,0,'truncated'),(60,30,1,'rounded'),
                                (60,24,0,'identical'),(24,30,0,'rounded'),
                                (30,60,0,'identical')]:
        name=f'{fa}-{fb}-{phase}'
        a=source(2*fa)
        ids=np.arange(2*fb)*fa//fb+phase
        b=a[ids]
        if method!='identical':
            b=((b+(2 if method=='rounded' else 0))>>2).astype('u1')
        doc=trial(folder,probe,name,a,b,fa,fb)
        assert all(r['relation']==method and r['source']==ids[j] and
                   r['source_pts']==doc['source']['pts'][ids[j]] for j,r in enumerate(doc['rows']))
        repeated=[j for j in range(1,len(ids)) if ids[j]==ids[j-1]]
        assert [r['output'] for r in doc['rows'] if 'repeat_after' in r]==repeated
        skips=sorted(set(range(int(ids[0]),int(ids[-1])+1))-set(ids))
        assert [x['source'] for x in doc['skipped_in_map']]==skips
        assert doc['unassigned_source']==sorted(set(range(len(a)))-set(ids)-set(skips))
        assert doc['cadence'] is not None
        assert (doc['cadence']['offset_min'],doc['cadence']['offset_max'])==(phase,phase)
        tests[name]=doc
    a=source(48)
    a[17]=a[16]
    b=a[::2].copy()
    doc=trial(folder,probe,'tie',a,b,48,24)
    tied=doc['rows'][8]
    assert tied['candidates']==[16,17] and tied['timing_only']==16 and 'source' not in tied
    tests['tie']=doc
    a=source(48)
    b=(a>>2).astype('u1')
    doc=trial(folder,probe,'expand',b,b.astype('<u2')*4,24,24)
    assert all(r['relation']=='shift-compatible' for r in doc['rows'])
    tests['expand']=doc
    c=b.copy()
    c[13]=((b[12].astype(int)+b[14].astype(int)+1)//2).astype('u1')
    c[20,-1]^=1
    doc=trial(folder,probe,'modified',b,c,24,24)
    assert [r['output'] for r in doc['rows'] if r['relation']=='unresolved']==[13,20]
    assert not doc['skipped_in_map']
    assert [r['timing_only'] for r in doc['rows'] if 'timing_only' in r]==[13,20]
    assert doc['unassigned_source']==[13,20]
    tests['modified']=doc
    inserted=np.insert(b,21,np.zeros_like(b[0]),axis=0)
    doc=trial(folder,probe,'insert',b,inserted,24,24)
    assert doc['rows'][21]['relation']=='unresolved' and 'timing_only' not in doc['rows'][21]
    assert not doc['skipped_in_map'] and not doc['unassigned_source']
    assert doc['cadence'] is None and len(doc['segments'])==2
    assert [s['offset_min'] for s in doc['segments']]==[0,-1]
    tests['insert']=doc
    edit=b.copy()
    edit[4:8]=edit[4:8][::-1]
    doc=trial(folder,probe,'reorder',b,edit,24,24)
    assert not doc['ordered'] and not doc['skipped_in_map']
    tests['reorder']=doc
    base=source(120)
    ids=np.arange(0,120,2)
    ids[30:]+=1
    doc=trial(folder,probe,'phase-change',base,base[ids],60,30)
    assert doc['cadence'] is None
    assert [(s['first_output'],s['last_output'],s['offset_min']) for s in doc['segments']]==[(0,29,0),(30,59,1)]
    assert [x['source'] for x in doc['skipped_in_map'] if x['between_outputs']==[29,30]]==[59,60]
    assert [x['source'] for x in doc['skipped_in_map']]==sorted(set(range(120))-set(ids))
    assert not doc['unassigned_source']
    tests['phase-change']=doc
    # A variable clock must suppress the phase inference even with perfect anchors.
    changed=dict(doc['output'],pts=doc['output']['pts'].copy())
    changed['pts'][15]+=10
    assert infer(doc['source'],changed,{j:{i} for j,i in enumerate(ids)})==(None,{},[])
    doc=trial(folder,probe,'lossy',a,b,24,24,True)
    assert not links(doc) and doc['cadence'] is None and not doc['skipped_in_map']
    tests['lossy']=doc
    tests.update(conversions(folder,probe))
    return tests


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('probe',type=Path)
    p.add_argument('result',type=Path)
    p.add_argument('--keep',type=Path)
    args=p.parse_args()
    if not __debug__ or args.result.exists():
        p.error('Enable assertions and choose a fresh report file')
    probe=args.probe.resolve(strict=True)
    if args.keep:
        args.keep.mkdir()
        results=run(args.keep,probe)
    else:
        with TemporaryDirectory() as d:
            results=run(Path(d),probe)
    with args.result.open('x') as out:
        json.dump(results,out,indent=2)
        out.write('\n')
    for name,doc in results.items():
        print(name,len(doc['rows']),len(doc['skipped_in_map']),
              sum('repeat_after' in r for r in doc['rows']),doc['cadence'])


if __name__=='__main__':
    main()
