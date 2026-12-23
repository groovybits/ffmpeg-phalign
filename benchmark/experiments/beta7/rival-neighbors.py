# SPDX-License-Identifier: LGPL-2.1-or-later
"""At the lost clean coordinates, compare decoded deliveries before and after the edit."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
e = runpy.run_path(str(HERE/'rival-edits.py'))
a, bench, ensure, budget, m = (e[k] for k in ('a','bench','ensure','budget','m'))


def tiles(ff, raw):
    # Same gray and color thumbnail operations as the CLI on 8-bit limited YUV.
    vf = ('split=2[grayin][colorin];[grayin]scale=32:32:flags=area,format=gray[yl];'
          '[colorin]scale=32:32:flags=area,format=yuv444p,extractplanes=u+v[cb][cr];'
          '[yl][cb][cr]vstack=inputs=3')
    result = subprocess.check_output([ff,'-nostdin','-v','error',*m.raw_input(m.CLOCK),
        '-filter_threads','1','-vf',vf,'-fps_mode','passthrough','-threads','1',
        '-pix_fmt','gray','-f','rawvideo','-'],input=raw,timeout=60)
    ensure(len(result)*m.SIZE==len(raw)*3072,'Thumbnail size')
    return result


def compare(name, row, trial, cases, args):
    def load(ident):
        entry = bench.BY_ID[ident]
        ensure(entry['split']=='development' and entry['kind']=='progressive','Invalid source')
        f = m.source(entry,args.cache,args.checkpoints,True,a['FLOOR'])
        return m.decode(f,m.N,True)
    source = row['source']
    ref = load(source)
    other = load(bench.BY_ID[source]['other']) if row['case']=='ad_insert' else None
    raw, _, _, rate, _, _ = m.progressive(ref,row['case'],other)
    base = a['delivered'](ref,other,row)[1]
    normal = tiles(args.ffmpeg,base)
    _, site = trial['ij']
    answer = {}
    for key, case in cases.items():
        if not case['lost']:
            continue
        control = trial['edits'][key]
        patch = bytearray(raw[site])
        for p in e['region'](*trial['xy'],2 if key=='Cr17' else 0):
            patch[p] = min(255,max(0,patch[p]+control['step']))
        changed = list(raw)
        changed[site] = bytes(patch)
        data, stamps = a['encode'](changed,rate,row['case'])
        ensure(sha256(data).hexdigest()==control['sha256'] and stamps==row['pts_ms'][1],'Delivery changed')
        new = tiles(args.ffmpeg,data)
        result = []
        for i,j in case['lost']:
            ensure(j!=site and raw[j]==ref[i],'Wrong clean site')
            start = j*m.SIZE
            pixels = [abs(b-c) for b,c in zip(base[start:start+m.SIZE],data[start:start+m.SIZE],strict=True)]
            pos = j*3072
            small = [abs(b-c) for b,c in zip(normal[pos:pos+3072],new[pos:pos+3072],strict=True)]
            result.append([i,j,j-site,sum(bool(n) for n in pixels),max(pixels),
                           sum(bool(n) for n in small[:1024]),sum(bool(n) for n in small[1024:]),max(small)])
        answer[key] = result
    return answer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('clock',type=Path)
    p.add_argument('ffmpeg',type=Path)
    for k in ('cache','checkpoints'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args = p.parse_args()
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    records = json.loads((HERE/'rival-actual.json').read_bytes())
    edits = json.loads((HERE/'rival-edits.json').read_bytes())
    files = [Path(__file__),HERE/'rival-edits.py',HERE/'vote-audit.py',args.clock,args.ffmpeg,
             Path(m.__file__),*[Path(shutil.which(x)) for x in ('ffmpeg','ffprobe')]]
    version = a['checksum']([m.sha(f) for f in files])
    results = {}
    counts = Counter()
    for name,row,_,accepted,_ in budget['inventory'](args.clock):
        if name not in records or not any(r['lost'] for r in records[name].values()):
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        sig = a['checksum']([version,name,row['decoded_sha256'],row['pts_ms'],edits[name],records[name]])
        def calculate():
            return compare(name,row,edits[name],records[name],args)
        entry = a['checkpoint'](args.checkpoints/(name+'.json'),sig,calculate)
        results[name] = entry
        for key,orig in records[name].items():
            readings = entry.get(key,[])
            ensure([v[:2] for v in readings]==orig['lost'],'Lost coordinates changed')
            for i,j,t,n,peak,y,c,l in readings:
                ensure((i,j) in accepted and (n or not(y or c)) and j-edits[name]['ij'][1]==t,'Wrong site')
                counts.update(lost=1,raw_same=int(n==0),tiles_same=int(y+c==0),gray_same=int(y==0),
                              small_peak=int(peak<=2),tile_peak=int(l<=1))
        print(name,file=sys.stderr,flush=True)
    ensure(counts['lost']==45,'Missing measurements')
    print(dict(counts),file=sys.stderr)
    if args.verify:
        ensure(results==json.loads(args.verify.read_bytes()),'Different neighbors')
    else:
        print(json.dumps(results,sort_keys=True))


if __name__=='__main__':
    main()
