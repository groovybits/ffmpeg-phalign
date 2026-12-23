# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit 50 fps field-order reversals with the native CLI and both filter pins.

With no options, audit the recorded maps. With --preview, run or resume the
baseline. Also supply --candidate to check the research pair and emit JSON.
All clips are generated. They do not enter the release benchmark.
Only the reference, delivery and 20 ms PTS go into the tools. Each map
must agree in both orders and between the two native interfaces before
we compare it against the known edits. Correct additions and losses are
relative to the preview on the very same input. The separate also_missing
field compares unchanged positions with the candidate's own clean encode.

A held gate exits 1 after writing the measurements. An identical decode
still counts as wrong if the edited position is returned. Withholding it
cannot establish detection of the underlying edit. All positions are
zero-based. Frame counts include re-use across controlled experiments.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
native = runpy.run_path(str(HERE/'rival-actual.py'))
fixture = runpy.run_path(str(HERE/'field-controls.py'))['fixture']
encode = runpy.run_path(str(HERE/'sync-challenge.py'))['encode']
a,m,ensure = (native[k] for k in ('a','m','ensure'))
AREA = 256*144
RATE = '50/1'
EDITS = ('changed_patch','smaller','striped','cb','cr')
NEGATIVES = ('chroma','shared_strip','repeat','near_repeat')
# The first x264 probes were at odd indices. Both members of each swap
# are tested separately after a clean CRF 28 result showed the reverse
# orientation was selected. Coordinates are on the delivered
# luma grid, with x and y denoting the top left of a 16x12 test rectangle.
GROUPS = {'raw':(20,9,124,56,None), 'avc18':(48,19,40,90,18), 'avc28':(48,33,184,30,28)}


def fresh(n):
    # Moving, textured signals on all planes. Keep headroom for the edits.
    buf = np.empty((n,m.SIZE),np.uint8)
    y,x = np.mgrid[:144,:256]
    for k,image in enumerate(buf):
        ramp = (3*x+5*y+14*k+(x//41)*11+(y//27)*17)%151
        fine = (((x-k)//4+(y+k)//6)%2)*19
        image[:AREA] = (32+ramp+fine).ravel()
        image[AREA:AREA+9216] = (88+(x[::2,::2]+2*k)%73).ravel()
        image[AREA+9216:] = (90+(y[::2,::2]+3*k)%69).ravel()
    return buf


def mask(tag,x,y):
    if tag in ('cb','cr'):
        start = AREA + (tag=='cr')*9216
        return np.arange(start,start+9216).reshape(72,128)[y//2:y//2+6,x//2:x//2+8]
    plane = np.arange(AREA).reshape(144,256)
    if tag=='smaller':
        return plane[y+2:y+10,x+4:x+12]
    return plane[y:y+12,x:x+16]


def interventions(group):
    yield 'positive'
    yield from EDITS
    if group!='raw':
        yield from ('opposite_'+tag for tag in EDITS)


def clips():
    for group,(n,origin,x,y,crf) in GROUPS.items():
        ref = fixture(n) if crf is None else fresh(n)
        base = ref[np.arange(n)^1]
        base[::2,:AREA] += 1 if crf is None else 4
        for label in interventions(group):
            tag = label.removeprefix('opposite_')
            j = origin ^ int(label!=tag)
            data = base.copy()
            if tag!='positive':
                roi = mask(tag,x,y)
                data[j,roi] += 17 if tag in ('cb','cr') else 6
                if tag=='striped':
                    data[j,roi[:,1::2]] -= 12
                ensure(np.count_nonzero(data!=base)==roi.size,'Unexpected edit extent')
            if crf is not None:
                decoded,pts = encode([frame.tobytes() for frame in data],RATE,crf)
                ensure(pts==list(range(0,20*n,20)),'AVC clock changed')
                data = np.frombuffer(decoded,np.uint8).reshape(n,m.SIZE)
            if tag=='positive':
                clean = data
                change = None
            else:
                delta = data[j,roi].astype(np.int16)-clean[j,roi]
                change = dict(target=[j^1,j],samples=int(roi.size),changed=int(np.count_nonzero(delta)),
                              maximum=int(np.abs(delta).max()),same_frame=np.array_equal(data[j],clean[j]),
                              same_delivery=np.array_equal(data,clean))
            yield group,label,ref,data,change
        if crf is None:
            color = base.copy()
            color[:,AREA:] = 208
            yield group,'chroma',ref,color,None
            left,right = ref.copy(),base.copy()
            left[:,:256*124] = 48
            right[:,:256*124] = 188
            yield group,'shared_strip',left,right,None
            left,right = np.tile(ref,(2,1)),np.tile(base,(2,1))
            yield group,'repeat',left,right,None
            left[n:,AREA:] += 1
            right[n:,AREA:] += 1
            yield group,'near_repeat',left,right,None


def measure(args):
    args.checkpoints.mkdir(parents=True,exist_ok=True)
    tempfile.tempdir = str(args.checkpoints.resolve())
    sources = [HERE/'rival-actual.py',Path(native['compare'].__file__),Path(m.__file__)]
    builds = {}
    for label,path in [('preview',args.preview),('candidate',args.candidate)]:
        if path is None:
            continue
        tools = [path/k for k in ('framealign','ffmpeg')]
        key = a['checksum']([m.sha(p) for p in [*tools,*sources]])
        builds[label] = (tools,key)
    cases = {}
    for group,tag,left,right,change in clips():
        name = group+'-'+tag
        hashes = [sha256(v).hexdigest() for v in (left,right)]
        result = dict(sha256=hashes,change=change)
        n = len(left)
        pts = [list(range(0,20*n,20))]*2
        frames = [[f.tobytes() for f in stream] for stream in (left,right)]
        for label,(tools,key) in builds.items():
            def check():
                report = native['maps'](tools,frames,pts,[RATE,RATE])
                return dict(pairs=report['pairs'],map_digest=a['checksum'](report))
            signature = a['checksum']([key,hashes,pts,RATE])
            result[label] = a['checkpoint'](args.checkpoints/(signature+'.json'),signature,check)
        cases[name] = result
        print(name,*(len(result[label]['pairs']) for label in builds),file=sys.stderr,flush=True)
    return cases


def score(cases):
    required = {g+'-'+t for g in GROUPS for t in interventions(g)}
    ensure(set(cases)==required|{'raw-'+k for k in NEGATIVES},'Missing trial')
    summary = {}
    for name,result in cases.items():
        group,label = name.split('-',1)
        tag = label.removeprefix('opposite_')
        n,j,_,_,_ = GROUPS[group]
        j ^= int(label!=tag)
        target = (j^1,j)
        # The original 20-picture pattern repeats every 16. Never credit
        # either copy of the four repeated endpoints as a unique match.
        unique = range(4,16) if group=='raw' else range(n)
        truth = {(i,i^1) for i in unique} if tag not in NEGATIVES else set()
        if tag in EDITS:
            truth.remove(target)
            clean = cases[group+'-positive']
            change = result['change']
            ensure(target==tuple(change['target']) and clean['sha256'][0]==result['sha256'][0]
                   and change['same_delivery']==(clean['sha256'][1]==result['sha256'][1]),
                   'Wrong intervention or clean reference')
            if change['same_delivery']:
                ensure(all(result[k]==clean[k] for k in ('candidate','preview')),
                       'Different answers on identical inputs')
        if tag in ('repeat','near_repeat'):
            n *= 2
        before,after = [set(map(tuple,result[label]['pairs'])) for label in ('preview','candidate')]
        for tool,points in (('preview',before),('candidate',after)):
            pairs = result[tool]['pairs']
            ensure(len(points)==len(pairs) and all(0<=i<n and 0<=k<n for i,k in points)
                   and all(i<u and k<v for (i,k),(u,v) in zip(pairs,pairs[1:])),
                   'Unexpected map')
        old,now = before&truth,after&truth
        tested = set(map(tuple,cases[group+'-positive']['candidate']['pairs']))
        row = dict(eligible=len(truth),before=len(old),after=len(now),gained=sorted(now-old),
                   lost=sorted(old-now),prior_wrong=sorted(before-truth),wrong=sorted(after-truth),
                   new_wrong=sorted(after-truth-before),removed_wrong=sorted(before-truth-after))
        if tag in EDITS:
            # The other reciprocal member (j,j^1) is still an eligible
            # picture. No candidate may use either endpoint of the edit.
            crossed = {(p,q) for p,q in after if p==target[0] or q==target[1]}
            ensure(crossed<=after-truth,'Edited endpoint was credited')
            status = ('wrong' if crossed else
                      'identical_abstention' if change['same_delivery'] else
                      'clean_center_absent' if target not in tested else 'withheld')
            row.update(clean_target=target in tested,edited_target=target in after,
                       status=status,wrong_partner=sorted(crossed-{target}),
                       reciprocal=(j,j^1) in after,
                       also_missing=sorted((tested&truth)-after))
        summary[name] = row
    return json.loads(json.dumps(summary))


def audit(cases):
    summary = score(cases)
    failures = []
    unproven = []
    for group in GROUPS:
        positive = summary[group+'-positive']
        edits = {k:summary[group+'-'+k] for k in interventions(group) if k!='positive'}
        if not positive['after']:
            failures.append(group+' clean coverage empty')
        exempt = {tuple(v['change']['target']) for k,v in cases.items()
                  if k.startswith(group+'-') and v['change'] and v['change']['same_delivery']}
        tested = {tuple(cases[group+'-'+k]['change']['target']) for k,v in edits.items()
                  if v['clean_target']}
        centers = {tuple(cases[group+'-'+k]['change']['target']) for k in edits}
        if not tested:
            unproven.append(group)
        if not tested and centers-exempt:
            failures.append(group+' clean center absent')
        print(group,'clean',positive['before'],'->',positive['after'],'tested',sorted(tested),
              'identical input targets',sorted(exempt),file=sys.stderr)
        print(group,'edits',dict(Counter(v['status'] for v in edits.values())),
              'unsafe',[k for k,v in edits.items() if v['status']=='wrong'],file=sys.stderr)
    for group in (*GROUPS,'negative'):
        rows = [r for k,r in summary.items()
                if ('negative' if k.split('-',1)[1] in NEGATIVES else k.split('-',1)[0])==group]
        sums = Counter({k:sum(r[k] for r in rows) for k in ('eligible','before','after')})
        sums.update({k:sum(len(r[k]) for r in rows)
                     for k in ('gained','lost','prior_wrong','wrong','new_wrong','removed_wrong')})
        print(group,dict(sums),file=sys.stderr)
        if sums['lost'] or sums['new_wrong'] or sums['wrong']:
            failures.append(group+' wrong or lost')
    print('Groups without clean center coverage',unproven,file=sys.stderr)
    return dict(cases=cases,summary=summary,failures=failures,unproven=unproven)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('preview','candidate','checkpoints','verify'):
        parser.add_argument('--'+key,type=Path)
    args = parser.parse_args()
    if args.preview:
        ensure(args.checkpoints,'Provide a checkpoint directory')
        current = measure(args)
        if not args.candidate:
            print('Baseline only. No candidate scored.',file=sys.stderr)
            sys.exit(0)
        result = audit(current)
        if args.verify:
            ensure(result==json.loads(args.verify.read_bytes()),'Recorded control result changed')
        else:
            print(json.dumps(result,sort_keys=True))
    else:
        ensure(not args.candidate,'Provide a preview build for comparison')
        saved = json.loads((args.verify or HERE/'swap-controls.json').read_bytes())
        result = audit(saved['cases'])
        ensure(result==saved,'Recorded totals changed')
    if result['failures']:
        print('Control gate held:',result['failures'],file=sys.stderr)
        sys.exit(1)
