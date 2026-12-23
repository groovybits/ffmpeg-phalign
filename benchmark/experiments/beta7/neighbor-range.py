# SPDX-License-Identifier: LGPL-2.1-or-later
"""Can a single patch cutoff distinguish each rescued center from the changed versions?"""
import argparse
import json
import runpy
from hashlib import sha256
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
bars = runpy.run_path(str(HERE/'neighbor-stripes.py'))
s, m, read, budget, ensure = (bars[k] for k in ('s','m','read','budget','ensure'))


def residuals(pair, point):
    samples = [np.frombuffer(stream,dtype=np.uint8,count=m.SIZE,offset=index*m.SIZE)
               for index,stream in zip(point,pair,strict=True)]
    diff = samples[0].astype(np.int32)-samples[1]
    # Report sums scaled to the same denominator (96 samples) for all planes.
    signed, absolute = [], []
    for start,scale in [(0,1),(36864,2),(46080,2)]:
        w,h = 256//scale,144//scale
        v = diff[start:start+w*h].reshape(h,w)
        for values,report in [(v,signed),(np.abs(v),absolute)]:
            prefix = np.pad(values.cumsum(0).cumsum(1),((1,0),(1,0)))
            dx,dy,step = 12//scale,8//scale,4//scale
            total = prefix[dy:,dx:]+prefix[:-dy,:-dx]-prefix[:-dy,dx:]-prefix[dy:,:-dx]
            ensure((w-dx)%step==0 and (h-dy)%step==0,'Edges off grid')
            report.append(int(np.abs(total[::step,::step]).max())*scale**2)
    return [signed,absolute]


def mild(pair, name, site):
    # Hold these controls apart from the 27 returned errors. This checks the
    # center screen in isolation, with a different location and orientation.
    i,j = site
    seed = sha256(f'rows/{name}/{i}/{j}'.encode()).digest()
    xy = [2*(seed[0]%121),2*(seed[1]%67)]
    out = {}
    for plane,channel in enumerate(['Y','Cb','Cr']):
        scale = 1 if plane==0 else 2
        for key in ['flat3','rows4']:
            b = bytearray(pair[1])
            for k,pos in enumerate(s['e']['region'](*xy,plane)):
                dy = k//(16//scale)
                dv = 3 if key=='flat3' else 4*(-1 if (dy*scale//2)%2 else 1)
                index = j*m.SIZE+pos
                b[index] = min(255,max(0,b[index]+dv))
            ensure(pair[1]!=b,'No intervention')
            out[key+'-'+channel] = residuals([pair[0],bytes(b)],site)
    return out


def summarize(results):
    records = [trial for rows in results.values() for trial in rows]
    def allow(reading):
        signed,absolute = reading
        return max(signed)<4*96 and max(absolute)<=6*96
    print('Combined screen, clean',sum(allow(r['clean']) for r in records),
          'old errors passing',sum(allow(p) for r in records for p in r['wrong'].values()))
    for label in sorted(records[0]['mild']):
        print(label,'pass screen',sum(allow(r['mild'][label]) for r in records),'of',len(records))
    for k,name in enumerate(['signed','absolute']):
        clean = [max(r['clean'][k]) for r in records]
        # Baseline failures do not count as prevented admissions. Limit this
        # test to the known unsafe retries actually returned in both tools.
        unsafe = [max(row[k]) for r in records for row in r['wrong'].values()]
        same = sum(r['clean'][k]==row[k] for r in records for row in r['wrong'].values())
        ensure(len(clean)==8 and len(unsafe)==27,'Control counts')
        print(name,'clean peaks /96',sorted(clean),'first unsafe /96',min(unsafe),
              'clean below first unsafe',sum(v<min(unsafe) for v in clean),
              'unchanged per-plane triplets',same)


def main(args):
    isolates, edits, probes = [read(k+'.json') for k in ('rival-isolate','rival-edits','neighbor-stripes')]
    probes = probes['cases']
    variants = {k:(plane,amp) for k,plane,amp in bars['PROBES']}
    out = {}
    for name,row,_,_,_ in budget['inventory'](args.clock):
        if name not in probes:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        base,raw,rate = s['inputs'](row,args)
        edit = edits[name]
        rows = {}
        for record in probes[name]:
            site,change = tuple(record['site']),record['change']
            if site not in rows:
                pair = s['isolated'](raw,rate,row,base,edit['edits'][change],edit['ij'][1],
                                     edit['xy'],isolates[name][change]['sha256'])
                rows[site] = (pair,dict(site=site,change=change,clean=residuals(pair,site),
                                        mild=mild(pair,name,site),wrong={}))
            pair,report = rows[site]
            ensure(report['change']==change,'Different neighbor')
            if record['wrong']:
                label = record['variant']
                altered = bars['alter'](pair,name,site,*variants[label])
                ensure(sha256(altered[1]).hexdigest()==record['digest'] and
                       record['wrong']==[list(site)],'Not a measured false addition')
                report['wrong'][label] = residuals(altered,site)
        out[name] = [report for _,report in rows.values()]
    if args.verify:
        ensure(json.loads(args.verify.read_bytes())==json.loads(json.dumps(out)),'Residuals differ')
        summarize(out)
    else:
        print(json.dumps(out,sort_keys=True))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('clock',type=Path)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--checkpoints',type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    opts = p.parse_args()
    opts.checkpoints.mkdir(parents=True,exist_ok=True)
    main(opts)
