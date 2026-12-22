# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exchange one decoded picture across Crew contexts without a fresh lossy encode."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'brackets'/'paired'
sys.path[:0] = [str(OLD.parent/'prediction'),str(HERE.parents[1])]
from crossover import measure_raw, fixture, ensure, room
from predict import PROFILES, encode, probe

EARLY=(11,13,15)
TARGET=(33,28)


def exchange(root, build, cache, floor, gop):
    test = fixture.test
    src = test.m.source(test.bench.BY_ID['crew'],cache,root,True,floor).resolve()
    paths,meta,gold,_ = test.assemble(root,{'crew':src},('crop','crew','crew','different'),{'crew':48})
    frozen={tuple(r['edits']):r for r in map(json.loads,(OLD/'context.jsonl').read_text().splitlines())}
    contexts,centers,spill={},{},{}
    profile='g'+str(gop)
    PROFILES[profile]=(gop,2)
    for early in (False,True):
        for mixed in (False,True):
            room(root,floor)
            ids = EARLY*early+(33,)*mixed
            with TemporaryDirectory(dir=root) as d:
                job=Path(d)
                holes={p for p in gold if p[0] in ids}
                b=fixture.changed(job,src,48,'crew','crop',holes,1)[0] if ids else paths[1]
                if gop!=15:
                    raw=job/'variant.y4m' if ids else root/'stamped1.y4m'
                    b=job/'delivery.ts'
                    encode(b,raw,profile,[])
                info,keys,types=probe(b,profile,[])
                pixels=fixture.decode(build[1],b,43)
                center=pixels[28].copy()
                digest=sha256(center.tobytes()).hexdigest()
                centers[early,mixed]=(center,digest,info["sha256"],types[28])
                if gop==15:
                    ensure(frozen[ids]['streams']==[meta[0]['sha256'],info['sha256']] and
                           frozen[ids]['center']==digest,'Changed encoded control')
                if not mixed:
                    contexts[early]=pixels
                else:
                    changed=[i for i,(x,y) in enumerate(zip(contexts[early],pixels))
                             if i!=28 and not (x==y).all()]
                    if changed:
                        ensure(gop==10,'Changing target also changed its context')
                        real,_=fixture.measure(job,build,[paths[0],b],[meta[0],info],gold-holes)
                        spill[early]=dict(also_changed=changed,encoded_pairs=sorted(real))
    for earlier,context in contexts.items():
        for (donor,mixed),(picture,digest,stream,kind) in centers.items():
            room(root,floor)
            actual=context.copy()
            actual[28]=picture
            ids=EARLY*earlier+(33,)*mixed
            truth={p for p in gold if p[0] not in ids}
            result=measure_raw(root,paths[0],meta[0],actual,build,truth)
            if gop==15 and earlier==donor:
                ensure(list(map(list,result['pairs']))==frozen[ids]['pairs'],'Lossless replay drift')
            # Some prediction structures propagate a change beyond B28. Keep the
            # real map separate from the deliberately isolated, raw-pixel swap.
            if earlier==donor and mixed and earlier in spill:
                result.update(spill[earlier])
            yield dict(gop=gop,context_early=earlier,center_early=donor,blend=mixed,
                       center=digest,bitstream=stream,kind=kind,**result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('cache','build','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--floor-gib',type=int,default=16)
    p.add_argument('--gop',type=int,choices=(10,15,20),default=15)
    args=p.parse_args()
    ensure(args.floor_gib>=0,'Negative floor')
    build=[(args.build/k).resolve(strict=True) for k in ('framealign','ffmpeg')]
    floor=args.floor_gib*2**30
    room(args.out.parent,floor)
    with TemporaryDirectory(dir=args.out.parent) as folder,args.out.open('x') as out:
        for r in exchange(Path(folder).resolve(),build,args.cache,floor,args.gop):
            print(json.dumps(r,separators=(',',':')),file=out,flush=True)
            print(r['gop'],r['context_early'],r['center_early'],r['blend'],TARGET in r['pairs'],
                  len(r['pairs']),len(r['wrong']),flush=True)
