# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated format checks. Independent of the research score and cache."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

BENCH = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BENCH))
import colour
import compare
import media as m

N = 18
KEPT = [i for i in range(2,N) if i != 9]
EXPECTED = list(zip(KEPT,range(len(KEPT))))
W,H = 256,144


def chart():
    """A deterministic moving chart with distinct luminance patches and two edits."""
    tiles = np.random.default_rng(616).integers(0,7,(N,9,16))
    levels = np.array([.015,.055,.115,.23,.40,.63,.91])
    return np.repeat(np.repeat(levels[tiles],16,1),16,2)


def frames(light,fmt,trc):
    """Encode relative linear light into SDR, or into HDR at 203 nit diffuse white."""
    if trc=='smpte2084':
        p=(light*203/10000)**(2610/16384)
        signal=((3424/4096+(2413/128)*p)/(1+(2392/128)*p))**(2523/32)
    elif trc=='arib-std-b67':
        s=(light*203/1000)**(1/1.2)
        signal=np.where(s<=1/12,np.sqrt(3*s),.17883277*np.log(np.maximum(1e-9,12*s-.28466892))+.55991073)
    else:
        signal=light**(1/2.4)
    factor = 4 if fmt.endswith('10le') else 1
    samples = W*H//dict(yuv420=4,yuv422=2,yuv444=1)[fmt[:6]]
    data=np.empty((len(signal),W*H+2*samples),dtype='<u2' if factor==4 else 'u1')
    data[:,:W*H]=np.rint(factor*(16+219*signal.reshape(len(signal),-1)))
    # Nonzero low bits in the chroma planes catch accidental truncation on extraction.
    data[:,W*H:W*H+samples] = 128*factor + int(factor==4)
    data[:,W*H+samples:] = 128*factor - int(factor==4)
    return [a.tobytes() for a in data]


def tagged(path,raw,fmt,trc):
    hdr = trc != 'bt709'
    matrix,prim = ('bt2020nc','bt2020') if hdr else ('bt709','bt709')
    m.ff('-f','rawvideo','-video_size',f'{W}x{H}','-pixel_format',fmt,'-framerate','25',
         '-i','pipe:0','-vf', f'setparams=range=tv:color_trc={trc}:color_primaries={prim}:colorspace={matrix}',
         '-c:v','ffv1','-threads','1','-color_range','tv','-colorspace',matrix,
         '-color_trc',trc,'-color_primaries',prim,path,data=b''.join(raw))
    proxy,info=colour.normalize(path,len(raw))
    m.ensure(not info['assumed_tags'] and info['source']['pix_fmt']==fmt and
             info['source']['color_transfer']==trc, 'Wrong or assumed colour tags')
    return proxy,info


def select(ff,path,indices,raw,fmt):
    expression = '+'.join(f'eq(n,{i})' for i in indices)
    cmd = [ff,'-v','error','-nostdin','-xerror','-threads','1','-filter_threads','1',
           '-noauto_conversion_filters','-i',path,'-vf',"select='"+expression+"'",
           '-fps_mode','passthrough','-threads','1','-c:v','rawvideo','-pix_fmt','+'+fmt,
           '-f','rawvideo','pipe:1']
    actual=compare._invoke(cmd).stdout
    m.ensure(actual==b''.join(raw[i] for i in indices),f'Modified {fmt} original samples')
    return sha256(actual).hexdigest()


def compare_maps(build,d,raw):
    paths=[d/'left.mkv',d/'right.mkv']
    for p,data in zip(paths,raw):
        m.encode(data,'25',p,'identity')
    cli,ff = build/'framealign',build/'ffmpeg'
    invoke=compare._invoke
    def strict(cmd,*args,**kw):
        if Path(cmd[0]).resolve()==ff.resolve():
            cmd=[cmd[0],'-noauto_conversion_filters',*cmd[1:]]
        return invoke(cmd,*args,**kw)
    with patch.object(compare,'_invoke',strict):
        a=compare.run(cli,ff,'regional',paths,raw,d)
        b=compare.run(cli,ff,'regional',paths[::-1],raw[::-1],d)
    m.ensure(a==[(j,i) for i,j in b], 'Different reverse map')
    m.ensure(set(a)<=set(EXPECTED),f'False match {set(a)-set(EXPECTED)}')
    return a


def run(build):
    light=chart()
    jobs={}
    for fmt,trc in [('yuv420p10le','bt709'),('yuv422p10le','smpte2084'),('yuv444p10le','arib-std-b67')]:
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            src=[d/'a.mkv',d/'b.mkv']
            bfmt='yuv420p'
            orig=[frames(light,fmt,trc),frames(light[KEPT],bfmt,'bt709')]
            a,ai=tagged(src[0],orig[0],fmt,trc)
            b,bi=tagged(src[1],orig[1],bfmt,'bt709')
            pairs=compare_maps(build,d,[a,b])
            hashes=[select(build/'ffmpeg',path,indices,raw,pix) for path,indices,raw,pix in
                    zip(src,zip(*pairs),orig,(fmt,bfmt),strict=True)]
            jobs[fmt+'-'+trc]=dict(pairs=pairs,selected_original_sha256=hashes,source=ai,delivery=bi)
    moving=m.chunks(m.ff('-f','lavfi','-i','testsrc2=size=256x144:rate=25',
                         '-frames:v',str(N),'-c:v','rawvideo','-threads','1','-pix_fmt','yuv420p',
                         '-f','rawvideo','pipe:1'),N)
    for source,ref in [('cuts',frames(light,'yuv420p','bt709')), ('moving',moving)]:
        for name,graph in [
            ('crop','crop=248:144:4:0,scale=256:144:flags=bicubic'),
            ('border','scale=240:136:flags=area,pad=256:144:8:4:color=black'),
            ('resize','scale=128:72:flags=area,scale=256:144:flags=bicubic')]:
            with TemporaryDirectory() as tmp:
                changed=m.filter_raw([ref[i] for i in KEPT],graph,len(KEPT))
                jobs[source+'-'+name]=dict(pairs=compare_maps(build,Path(tmp),[ref,changed]),graph=graph)
            if name=='resize':
                continue
            # Positive controls use the specified crop/border, never a fitted transform.
            if name=='crop':
                lgraph='crop=248:144:4:0,pad=256:144:4:0:color=black'
                rgraph='scale=248:144:flags=area,pad=256:144:4:0:color=black'
                left=m.filter_raw(ref,lgraph,N)
            else:
                lgraph='identity'
                rgraph='crop=240:136:8:4,scale=256:144:flags=bicubic'
                left=ref
            right=m.filter_raw(changed,rgraph,len(KEPT))
            with TemporaryDirectory() as tmp:
                d=Path(tmp)
                pairs=compare_maps(build,d,[left,right])
                sums=[]
                for k,original in enumerate((ref,changed)):
                    indices=[p[k] for p in pairs]
                    if not indices:
                        break
                    path=d/f'original{k}.mkv'
                    m.encode(original,'25',path,'identity')
                    sums.append(select(build/'ffmpeg',path,indices,original,'yuv420p'))
                jobs[source+'-known-'+name]=dict(pairs=pairs,graph=graph,
                    proxies=[lgraph,rgraph],selected_original_sha256=sums)
    return jobs


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('build',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--baseline',type=Path,help='Fail on loss of any previous exact pair.')
    p.add_argument('--require-complete',action='store_true')
    args=p.parse_args()
    hashes={n:m.sha(args.build/n) for n in ('framealign','ffmpeg')}
    jobs=run(args.build.resolve())
    m.ensure(hashes=={n:m.sha(args.build/n) for n in hashes},'Binaries changed')
    base=json.loads(args.baseline.read_text())['tests'] if args.baseline else None
    args.output.write_text(json.dumps(dict(sha256=hashes,expected=EXPECTED,tests=jobs),indent=2)+'\n')
    for name,job in jobs.items():
        print(name,len(job['pairs']),'/',len(EXPECTED),'exact, wrong 0')
    if base:
        m.ensure(base.keys()==jobs.keys(),'Inconsistent format case list')
        for name,job in jobs.items():
            m.ensure(set(map(tuple,base[name]['pairs'])) <= set(job['pairs']), name+' dropped a match')
    for name,job in jobs.items():
        if args.require_complete or name.startswith('yuv'):
            m.ensure(job['pairs']==EXPECTED,name+' missed exact pairs')
