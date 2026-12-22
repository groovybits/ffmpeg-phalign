# SPDX-License-Identifier: LGPL-2.1-or-later
"""Build and verify an orientation-independent ledger of Benchmark 1.0 maps."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replay import ROOT, GROUPS, ORDERS, bench, ensure, m

VERSIONS = ('beta2', 'v28', 'v41', 'v42')
FIELDS = ('track','split','source','case','lineage','pts_ms','rate','boundary','decoded_sha256')
KINDS = ('correct','mixed_accepted','repeated_on_time','wrong_time','foreign_accepted')
KEYS = ('eligible','accepted',*KINDS)
EMPTY = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'


def read(path):
    return json.loads(path.read_text())


def expected():
    for track, split, folder in GROUPS:
        names = [r['id']+'.'+c for r in bench.SOURCES
                 if (r['track'], r['split']) == (track, split) for c in bench.recipes(r)]
        yield folder, track, split, names


def checked_pairs(row, pairs):
    a, b = map(len, row['pts_ms'])
    i = j = -1
    for u, v in pairs:
        ensure(type(u) is int and type(v) is int and i < u < a and j < v < b, 'Invalid pair path')
        i, j = u, v
    return set(map(tuple,pairs))


def classify(row, pairs):
    good = set(map(tuple,row['unique']))
    result = {k: set() for k in KINDS}
    for i, j in pairs:
        links = row['lineage'][j]
        if (i,j) in good:
            key = 'correct'
        elif not links:
            key = 'foreign_accepted'
        elif len(links)>1:
            key = 'mixed_accepted'
        elif links[0] == i:
            key = 'repeated_on_time'
        else:
            key = 'wrong_time'
        result[key].add((i,j))
    return result


def count(row, pairs):
    out = {k:len(v) for k,v in classify(row,pairs).items()}
    n = len(row['unique'])
    return dict(**out,eligible=n,accepted=len(pairs),cases=1,missed=n-out['correct'],
                targets=int(n>0),empty=int(n>0 and not pairs),
                perfect=int(n>0 and n==out['correct']==len(pairs)))


def delta(unique, old, new):
    gained, removed = new-old, old-new
    return dict(gained=sorted(gained & unique),lost=sorted(removed & unique),
                added_other=sorted(gained-unique),removed_other=sorted(removed-unique))


def validate_truth(row):
    a,b = row['pts_ms']
    ensure(a and b and len(row['lineage'])==len(b),'Bad input lengths')
    ensure(all(all(x<y for x,y in zip(track,track[1:])) for track in (a,b)), 'Clock regression')
    ensure(all(0<=i<len(a) for links in row['lineage'] for i in links),'Bad edit index')
    unique = set(map(tuple,row['unique']))
    uses = Counter(g[0] for g in row['lineage'] if len(g)==1)
    ensure(len(unique)==len(row['unique']) and all(0<=j<len(b) and row['lineage'][j]==[i]
           and uses[i]==1 for i,j in unique),'Invalid eligible coordinates')
    ensure(len(row['decoded_sha256'])==2 and all(re.fullmatch('[a-f0-9]{64}',v)
           for v in row['decoded_sha256']), 'Input digest missing')
    return unique


def audit(r, pairs):
    a,b = [r['audit'][k] for k in ORDERS]
    for event,step in ((a,1),(b,-1)):
        pts = [[(t-side[0])*1000 for t in side] for side in r['pts_ms'][::step]]
        ensure(event['pts_us']==pts, 'Unexpected elapsed clock')
        ensure(len(event['cpu_us'])==2 and min(event['cpu_us'])>0,'Missing child CPU')
    ensure(a['distance']==b['distance'] and a['steps']==[[j,i,s] for i,j,s in b['steps']]
           and a['output_sha256']==b['output_sha256'][::-1],'Direction changed output')
    data = dict(distance=a['distance'],steps=a['steps'],pins=a['output_sha256'],
                hints=[a['hints'],b['hints']],cpu_us=[a['cpu_us'],b['cpu_us']])
    validate_trace(data,pairs)
    return data


def validate_trace(t,pairs):
    ensure(len(t['distance'])==len(t['steps'])==len(pairs),'Map and trace lengths differ')
    ensure(len(t['pins'])==2 and all(re.fullmatch('[a-f0-9]{64}',v) and
           (v==EMPTY)==(not pairs) for v in t['pins']), 'Bad output digests')
    ensure(all(0<=v<=64 for v in t['distance']), 'Invalid Hamming distance')
    ensure(len(t['hints'])==2 and min(t['hints'])>=0 and len(t['cpu_us'])==2 and
           all(len(z)==2 and min(z)>0 for z in t['cpu_us']), 'Invalid measurements')


def project(r, version):
    profile = 'beta2' if version=='beta2' else 'regional'
    f,b = [r['maps'][k][profile] for k in ORDERS]
    ensure(f==b and r['scores']['order_changes'][profile]==0,'Input order changed map')
    pairs = checked_pairs(r,f)
    item = dict(pairs=f)
    if 'audit' in r:
        item.update(audit(r,pairs))
    return item


def collect(roots):
    meta = {}
    rows = []
    for folder,track,split,names in expected():
        for version,root in roots.items():
            manifest = read(root/folder/'run.json')
            ensure(manifest.pop('expected')==names,'Unexpected manifest')
            profile = 'beta2' if version=='beta2' else 'regional'
            tools = manifest['matchers'][profile]
            ensure(tools==meta.setdefault(version,tools),'Mixed builds')
            ensure(manifest['encoders']==meta.setdefault('encoders',manifest['encoders']),'Encoder drift')
            if version in ('v41','v42'):
                for file in ('bench.py','compare.py','fields.py','media.py','score.py','sources.json'):
                    ensure(manifest['files'][file]==m.sha(ROOT/file),'Benchmark changed '+file)
                ensure(manifest['files']['replay.py']==m.sha(HERE/'replay.py'),'Runner changed')
        for name in names:
            records = {v:read(root/folder/(name+'.json')) for v,root in roots.items()}
            row = {k:records['v41'][k] for k in (*FIELDS,'unique')}
            validate_truth(row)
            for v,r in records.items():
                ensure(all(row[k]==r[k] for k in FIELDS),name+' input drift '+v)
                ensure('unique' not in r or r['unique']==row['unique'],name+' eligibility drift')
                item = project(r,v)
                check = count(row,set(map(tuple,item['pairs'])))
                for order in ORDERS:
                    stats = r['scores'][order]['beta2' if v=='beta2' else 'regional']
                    ensure(stats['ambiguous']==0 and all(stats[k]==check[k] for k in KEYS),
                           name+' score drift '+v+' '+order)
                row[v] = item
            rows.append(row)
    return rows,meta


def summary(rows):
    with (ROOT/'evidence/cases.csv').open() as f:
        frozen = {(r['source'],r['recipe'],r['direction']):r for r in csv.DictReader(f)}
    totals = defaultdict(Counter)
    changes = []
    exclusions = []
    plan = [(track,split,n) for _,track,split,names in expected() for n in names]
    ensure(len(rows)==len(plan)==397,'Incomplete replay')
    for (track,split,name),r in zip(plan,rows):
        ensure((track,split,name)==(r['track'],r['split'],r['source']+'.'+r['case']),'Wrong case')
        unique = validate_truth(r)
        maps = {}
        groups = (split,split+'/'+track,'source/'+r['source'],split+'/recipe/'+r['case'])
        for version in VERSIONS:
            item = r[version]
            pairs = maps[version] = checked_pairs(r,item['pairs'])
            stats = count(r,pairs)
            if version == 'beta2':
                for order in ORDERS:
                    baseline = frozen[r['source'],r['case'],order]
                    ensure(all(int(baseline['beta2_'+k])==stats[k] for k in KEYS),'Beta 2 drift '+name)
            if version in ('v41','v42'):
                validate_trace(item,pairs)
                for i,tool in enumerate(('cli','graph')):
                    stats[tool+'_cpu_us']=sum(order[i] for order in item['cpu_us'])
            for group in groups:
                totals[group+'/'+version].update(stats)
        for prior,current in (('beta2','v41'),('v28','v41'),('v41','v42'),('beta2','v42')):
            diff = delta(unique,maps[prior],maps[current])
            if any(diff.values()):
                changes.append(dict(case=name,split=split,prior=prior,current=current,**diff))
            for group in groups[:3]:
                totals[group+'/'+prior+'-'+current].update({k:len(s) for k,s in diff.items()})
        suspect = classify(r,maps['v42'])
        del suspect['correct']
        if any(suspect.values()):
            exclusions.append(dict(case=name,split=split,**{k:sorted(v) for k,v in suspect.items() if v}))
    return dict(totals=dict(totals),changes=changes,exclusions=exclusions)


def verify_replay(rows,root,version):
    # A local rebuild can have a different executable digest and CPU cost.
    # Compare every deterministic observation and verify one build throughout.
    rows=iter(rows)
    tools=None
    for folder,_,_,names in expected():
        manifest=read(root/folder/'run.json')
        if tools is None:
            tools=manifest['matchers']
        ensure(manifest['expected']==names and tools==manifest['matchers'],'Inconsistent replay')
        for name in names:
            row=next(rows)
            result=read(root/folder/(name+'.json'))
            ensure(all(result[k]==row[k] for k in (*FIELDS,'unique')),name+' input changed')
            actual=project(result,version)
            saved=dict(row[version])
            for item in (actual,saved):
                del item['cpu_us']
            ensure(actual==saved,name+' result changed')
    print(version,'matched all 397 cases in both directions')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collect',nargs=4,type=Path,metavar=('BETA2','V28','V41','V42'))
    parser.add_argument('--dir',type=Path,default=HERE)
    parser.add_argument('--check-run',type=Path,help='Compare measurements to the public ledger')
    parser.add_argument('--version',choices=('v41','v42'),default='v42')
    args=parser.parse_args()
    ledger=args.dir/'maps.jsonl'
    evidence=args.dir/'summary.json'
    if args.collect:
        rows,meta = collect(dict(zip(VERSIONS,args.collect)))
        result = summary(rows)
        args.dir.mkdir(exist_ok=True)
        with ledger.open('x') as f:
            for r in rows:
                print(json.dumps(r,separators=(',',':'),sort_keys=True),file=f)
        bench.put(evidence,dict(**result,builds=meta,sha256=m.sha(ledger)))
    stored=read(evidence)
    ensure(stored.pop('sha256')==m.sha(ledger),'Ledger digest changed')
    stored.pop('builds')
    rows=[json.loads(s) for s in ledger.read_text().splitlines()]
    result=json.loads(json.dumps(summary(rows)))
    ensure(stored==result,'Summary mismatch')
    if args.check_run:
        verify_replay(rows,args.check_run,args.version)
    for k,v in result['totals'].items():
        if k.count('/')==1 and not k.startswith('source/'):
            print(k, v)


if __name__=='__main__':
    main()
