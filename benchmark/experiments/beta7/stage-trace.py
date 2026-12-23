# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replay clean and isolated deliveries in memory, with no target labels in the Rust process."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE/'rival-neighbors.py'))
a, e, bench, ensure, budget, m, tiles = (helpers[k] for k in ('a','e','bench','ensure','budget','m','tiles'))
read = lambda name: json.loads((HERE/name).read_bytes())


def decks(ffmpeg, raw, times):
    data = []
    for image, clock in zip(raw,times,strict=True):
        ensure(len(image)==m.SIZE*len(clock), 'Frame count')
        data.append(struct.pack('<'+'q'*len(clock), *[1000*(t-clock[0]) for t in clock])+
                    image+tiles(ffmpeg,image))
    return data


def inspect(driver, data, raw, times, w=256, h=144):
    def direction(step):
        header = struct.pack('<4I',w,h,*map(len,times[::step]))
        lines = subprocess.check_output([driver],input=header+b''.join(data[::step]),timeout=60)
        result = {'slot':[]}
        for line in lines.decode().splitlines():
            key, sample = line.split(' ',1)
            rows = json.loads(sample)
            if key=='slot':
                result['slot'].append(rows)
            else:
                ensure(key not in result,'Duplicate stage')
                result[key]=rows
        ensure(result['initial']==result['fixed'],'Inconsistent initial pairs')
        return result
    forward = direction(1)
    reverse = direction(-1)
    rows = forward['final']
    ensure(rows==[[j,i,d,y,x,k] for i,j,d,x,y,k in reverse['final']],'Different orders')
    for key, points in forward.items():
        if key!='final':
            ensure(sorted(points)==sorted([[j,i,*v] for i,j,*v in reverse[key]]),'Direction changed '+key)
    pins = []
    frame = w*h*3//2
    for side in (0,1):
        stream = sha256()
        for p in rows:
            i = p[side]
            stream.update(raw[side][frame*i:frame*(i+1)])
        pins.append(stream.hexdigest())
    fields = dict(pairs=[p[:2] for p in rows],distance=[p[2] for p in rows],pins=pins)
    return forward, fields


def inputs(row, args):
    def load(ident):
        entry = bench.BY_ID[ident]
        ensure(entry['split']==row['split']!='reserve' and entry['kind']=='progressive','Source split')
        f = m.source(entry,args.cache,args.checkpoints,True,a['FLOOR'])
        return m.decode(f,m.N,True)
    source = row['source']
    ref = load(source)
    other = load(bench.BY_ID[source]['other']) if row['case']=='ad_insert' else None
    original = a['delivered'](ref,other,row)
    raw, _, _, rate, _, _ = m.progressive(ref,row['case'],other)
    return original,raw,rate


def encode(raw,rate,row,site,xy,plane,step,expected):
    changed = bytearray(raw[site])
    for p in e['region'](*xy,plane):
        changed[p] = min(255,max(0,changed[p]+step))
    altered = list(raw)
    altered[site] = bytes(changed)
    stream,ts = a['encode'](altered,rate,row['case'])
    ensure(row['pts_ms'][1]==ts and sha256(stream).hexdigest()==expected,'Unexpected perturbation')
    return stream


def isolated(raw,rate,row,original,change,site,xy,digest):
    stream = encode(raw,rate,row,site,xy,0,change['step'],change['sha256'])
    start, end = site*m.SIZE,(site+1)*m.SIZE
    b = original[1]
    hybrid = b[:start]+stream[start:end]+b[end:]
    ensure(hybrid!=b and sha256(hybrid).hexdigest()==digest,'Hybrid changed')
    return [original[0],hybrid]


def locate(probe,point):
    skip = ('fixed','winner','edge','consistent','checks')
    return [k for k,rows in probe.items() if k not in skip and any(r[:2]==point for r in rows)]


def detail(probe,i):
    return {k:[r[0]-i for r in probe.get(k,[]) if abs(r[0]-i)<=2]
            for k in ('winner','edge','consistent')}


def measure(row,trace,edit,experiments,args):
    original,raw,rate = inputs(row,args)
    pts = row['pts_ms']
    data = decks(args.ffmpeg,original,pts)
    clean, before = inspect(args.driver,data,original,pts)
    ensure(all(before[k]==trace[k] for k in before),'Clean map, distance or pin hash changed')
    ensure([p[3:] for p in clean['final']]==trace['steps'],'Clean steps changed')
    result = {}
    for key,record in experiments.items():
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        pair = isolated(raw,rate,row,original,edit['edits'][key],edit['ij'][1],edit['xy'],record['sha256'])
        prepared = data[:1]+decks(args.ffmpeg,pair[1:],pts[1:])
        after, fields = inspect(args.driver,prepared,pair,pts)
        ensure(a['checksum'](fields)==record['map_digest'],'Changed map, distance or pin hash')
        base, changed = [set(map(tuple,r['pairs'])) for r in (before,fields)]
        ensure([list(p) for p in sorted(base-changed)]==record['lost'] and
               [list(p) for p in sorted(changed-base)]==record['gained'],'Changed positions')
        result[key] = dict(lost=[[i,j,locate(clean,[i,j]),locate(after,[i,j])] for i,j in record['lost']],
                           windows=[[detail(clean,i),detail(after,i)] for i,j in record['lost']
                                    if 'sync' in locate(clean,[i,j])],
                           checks=[[[level for x,y,level in view.get('checks',[]) if (x,y)==(i,j)]
                                    for view in (clean,after)] for i,j in record['lost']],
                           before=a['checksum'](before), after=a['checksum'](fields),
                           initial_same=clean['initial']==after['initial'],
                           hints_same=clean['hints']==after['hints'])
    return result


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('clock','ffmpeg','driver'):
        p.add_argument(key,type=Path)
    for key in ('cache','checkpoints'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--stop-file',type=Path)
    p.add_argument('--verify',type=Path)
    args=p.parse_args()
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    return args


def main(args):
    edits,tests = read('rival-edits.json'), read('rival-isolate.json')
    version = a['checksum']([m.sha(path) for path in (Path(__file__),args.clock,args.ffmpeg,args.driver,
                HERE/'vote-audit.py',HERE/'rival-neighbors.py',HERE/'rival-edits.py',Path(m.__file__))])
    results = {}
    for name,row,trace,_,_ in budget['inventory'](args.clock):
        if name not in tests:
            continue
        ensure(row['split']=='development' and budget['fc'].category(row['case']) in
               ('edits','compression'),'Wrong group')
        key = a['checksum']([version,name,row['pts_ms'],row['decoded_sha256'],trace,edits[name],tests[name]])
        def run():
            return measure(row,trace,edits[name],tests[name],args)
        results[name] = a['checkpoint'](args.checkpoints/(name+'.json'),key,run)
        print(name,len(results[name]),file=sys.stderr,flush=True)
    ensure(results.keys()==tests.keys(),'Missing cases')
    if args.verify:
        ensure(results==json.loads(args.verify.read_bytes()),'Results differ')
    else:
        print(json.dumps(results,sort_keys=True))


if __name__=='__main__':
    main(cli())
