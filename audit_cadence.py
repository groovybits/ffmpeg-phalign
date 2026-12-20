"""Local progressive YUV420 clip inspector. No quality-score or frame-map changes."""
import argparse
from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def decode(path, output):
    if not path.is_file():
        raise ValueError('Provide a regular local video file')
    path = path.resolve()
    meta = json.loads(subprocess.check_output([
        'ffprobe','-v','error','-protocol_whitelist','file','-select_streams','v:0',
        '-read_intervals','%+#2050','-show_entries',
        'stream=width,height,pix_fmt,color_range,time_base,avg_frame_rate:frame=pts,width,height,pix_fmt,interlaced_frame',
        '-of','json',path],timeout=120))
    stream = meta['streams'][0]
    frames = meta['frames']
    w,h,fmt = (stream[k] for k in ('width','height','pix_fmt'))
    depths = {'yuv420p':8,'yuv420p10le':10}
    if fmt not in depths or w%2 or h%2 or not 0<len(frames)<=2048:
        raise ValueError('Use up to 2048 progressive even-size 8 or 10-bit YUV420 frames')
    if any((f['width'],f['height'],f['pix_fmt'],f['interlaced_frame'])!=(w,h,fmt,0)
           for f in frames):
        raise ValueError('Changing format or interlaced input')
    size = w*h*3//2*(1 if depths[fmt]==8 else 2)
    if size*len(frames)>268435456:
        raise ValueError('Trim inputs to 256 MiB of raw pictures per side')
    if any('pts' not in f for f in frames):
        raise ValueError('Missing presentation timestamp')
    pts = [f['pts'] for f in frames]
    if any(i>=j for i,j in zip(pts,pts[1:])):
        raise ValueError('Non-monotone PTS')
    subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-xerror','-threads','1',
        '-protocol_whitelist','file','-noautorotate','-i',path,'-map','0:v:0',
        '-fps_mode','passthrough','-frames:v','2049','-threads','1','-pix_fmt',fmt,
        '-f','rawvideo',output],check=True,timeout=120)
    if output.stat().st_size!=size*len(frames):
        raise ValueError('Probe and decode disagree')
    return dict(width=w,height=h,depth=depths[fmt],range=stream.get('color_range','unspecified'),
                rate=stream.get('avg_frame_rate'),time_base=stream['time_base'],pts=pts)


def infer(a,b,links):
    # For a constant sampling ratio, test an intercept in source-frame units.
    # Only unanimous, unique observations can support a timing hint.
    try:
        ratio=Fraction(a['rate'])/Fraction(b['rate'])
    except (ValueError,ZeroDivisionError,TypeError):
        return None,{},[]
    p,q=ratio.numerator,ratio.denominator
    if min(p,q)<1 or max(p,q)>120:
        return None,{},[]
    for clip in (a,b):
        pts=clip['pts']
        if any(abs((t-pts[0])*Fraction(clip['time_base'])-i/Fraction(clip['rate']))>Fraction(2,1000)
               for i,t in enumerate(pts)):
            return None,{},[]
    unique=[(j,next(iter(s))) for j,s in links.items() if len(s)==1]
    if len(unique)<6:
        return None,{},[]
    # Track possible offsets independently for each run. A change is only
    # located between observations. Don't extrapolate over the boundary.
    segments=[]
    hints={}
    def end_run(run,low,high):
        if len(run)<6:
            return
        left,right=run[0][0],run[-1][0]
        segments.append(dict(p=p,q=q,offset_min=low,offset_max=high,
                             first_output=left,last_output=right,support=len(run)))
        for j in range(left+1,right):
            candidates=links.get(j,{})
            k=(j*p+low)//q
            if (j*p+high)//q!=k or not (0<=k<len(a['pts'])):
                continue
            if not candidates or (len(candidates)>1 and k in candidates):
                hints[j]=k
    run=[]
    for j,i in sorted(unique):
        lo=i*q-j*p
        hi=lo+q-1
        if run and (lo>high or hi<low or j-run[-1][0]>5):
            end_run(run,low,high)
            run=[]
        low,high=(max(low,lo),min(high,hi)) if run else (lo,hi)
        run.append((j,i))
    end_run(run,low,high)
    full=segments[0] if len(segments)==1 and segments[0]['support']==len(unique) else None
    if full is None and q==1 and p>=2:
        # A rounded timestamp can cause the survivor to change phase periodically.
        # Require three observations per phase, unanimous support, no long holes.
        observed=sorted((j,i-j*p) for j,i in unique)
        if all(j-i<=5 for (i,_),(j,_) in zip(observed,observed[1:])):
            for period in range(2,13):
                groups=[[offset for j,offset in observed if j%period==k] for k in range(period)]
                if any(len(g)<3 or min(g)!=max(g) for g in groups):
                    continue
                offsets=[g[0] for g in groups]
                if max(offsets)-min(offsets)!=1:
                    continue
                lo,hi=observed[0][0],observed[-1][0]
                full=dict(p=p,q=q,offset_cycle=offsets,support=len(observed),
                          first_output=lo,last_output=hi)
                hints={}
                for j in range(lo+1,hi):
                    i=j*p+offsets[j%period]
                    candidates=links.get(j,{})
                    if 0<=i<len(a['pts']) and (not candidates or (len(candidates)>1 and i in candidates)):
                        hints[j]=i
                break
    return full,hints,segments


def inspect(a,b,probe):
    with TemporaryDirectory() as directory:
        pa,pb=Path(directory)/'a.raw',Path(directory)/'b.raw'
        source,output=decode(a,pa),decode(b,pb)
        if any(source[k]!=output[k] for k in ('width','height')):
            raise ValueError('Pixel comparisons require the same geometry')
        args=[probe,str(source['width']),str(source['height']),
              str(source['depth']),pa,str(output['depth']),pb]
        links=defaultdict(dict)
        used=defaultdict(list)
        with subprocess.Popen(args,stdout=subprocess.PIPE,text=True) as child:
            count=0
            for line in child.stdout:
                i,j,kind=line.split()
                i,j=int(i),int(j)
                count+=1
                if count>100000:
                    child.kill()
                    raise ValueError('Too many possible repeats to localize')
                links[j][i]=kind
                used[i].append(j)
            if child.wait():
                raise ValueError('Native sample comparison failed')
    cadence,hints,segments=infer(source,output,links)
    result=[]
    for j,t in enumerate(output['pts']):
        found=links.get(j,{})
        row=dict(output=j,output_pts=t)
        if len(found)==1:
            i,kind=next(iter(found.items()))
            row.update(source=i,source_pts=source['pts'][i],relation=kind)
            if len(used[i])>1:
                row['multiple_outputs']=True
                if j>0 and list(links.get(j-1,{}))==[i]:
                    row['repeat_after']=j-1
        elif found:
            row.update(relation='ambiguous',candidates=sorted(found))
        else:
            row['relation']='unresolved'
        if j in hints:
            row['timing_only']=hints[j]
        result.append(row)
    # Never bridge a run of unresolved or repeated source identities.
    skips=[]
    matched=[r['source'] for r in result if 'source' in r]
    ordered=all(i<=j for i,j in zip(matched,matched[1:]))
    for prev,cur in zip(result,result[1:]) if ordered else ():
        if 'source' in prev and 'source' in cur:
            for i in range(prev['source']+1,cur['source']):
                if i not in used:
                    skips.append(dict(source=i,source_pts=source['pts'][i],between_outputs=[prev['output'],cur['output']]))
    accounted=set(used)|{row['source'] for row in skips}
    remaining=[i for i in range(len(source['pts'])) if i not in accounted]
    return dict(source=source,output=output,cadence=cadence,segments=segments,
                rows=result,skipped_in_map=skips,ordered=ordered,
                unassigned_source=remaining)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','output','probe','report'):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    if args.report.exists():
        p.error('Use a fresh output path')
    doc=inspect(args.source,args.output,args.probe.resolve(strict=True))
    with args.report.open('x') as out:
        json.dump(doc,out,indent=2)
        out.write('\n')
