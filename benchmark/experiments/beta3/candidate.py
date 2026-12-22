# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare the compiled v43 repeat screen against v42 and the frozen diagnostic."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from audit import expected, project, count, classify, FIELDS, checked_pairs, m, ensure, bench, read
from verify import read_lines


def fingerprint(item):
    obj={k:v for k,v in item.items() if k!='cpu_us'}
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def collect(root,rows):
    runs={}
    builds=None
    source=iter(rows)
    for folder,_,_,names in expected():
        manifest=read(root/folder/'run.json')
        if builds is None:
            builds=manifest['matchers']
        ensure(builds==manifest['matchers'] and names==manifest['expected'],'Mixed builds or fixtures')
        ensure(manifest['files']['replay.py']==m.sha(HERE/'replay.py'),'Runner changed')
        for name in names:
            r=next(source)
            raw=read(root/folder/(name+'.json'))
            ensure(all(raw[k]==r[k] for k in (*FIELDS,'unique')),name+' inputs changed')
            item=project(raw,'v43')
            runs[name]=dict(cpu_us=item['cpu_us'],sha256=fingerprint(item))
            if fingerprint(item)!=fingerprint(r['v42']):
                runs[name]['trace']={k:v for k,v in item.items() if k!='cpu_us'}
    return dict(builds=builds,cases=runs)


def verify(rows,runs):
    expected_rows=read(HERE/'repeats.json')
    totals=defaultdict(Counter)
    ensure(len(rows)==len(runs)==len(expected_rows)==397,'Incomplete run')
    for row,proposal in zip(rows,expected_rows):
        name=row['source']+'.'+row['case']
        ensure(proposal['name']==name,'Wrong baseline order')
        record=runs[name]
        before=row['v42']
        actual=record.get('trace',before)
        ensure(fingerprint(actual)==record['sha256'],name+' trace mismatch')
        pairs=checked_pairs(row,actual['pairs'])
        prior=set(map(tuple,before['pairs']))
        repeat=classify(row,prior)['repeated_on_time']
        ensure(repeat==set(map(tuple,proposal['withheld'])),name+' wrong repeat prediction')
        ensure(prior-pairs==repeat and not pairs-prior,name+' other coordinate changed')
        stats=count(row,pairs)
        stats.update(withheld=len(repeat),lost=len((prior-pairs)&set(map(tuple,row['unique']))))
        stats.update(cli_us=sum(t[0] for t in record['cpu_us']),graph_us=sum(t[1] for t in record['cpu_us']))
        for group in (row['split'],row['split']+'/'+row['track'],'source/'+row['source'],
                      row['split']+'/recipe/'+row['case']):
            totals[group].update(stats)
    return dict(totals)


def edges(path):
    old=read_lines(HERE/'extra.jsonl')
    new=read_lines(path)
    ensure(len(old)==len(new)==24,'Missing extra controls')
    for a,b in zip(old,new):
        ensure((a['title'],a['case'])==(b['title'],b['case']),'Changed edit')
        ensure([p for p in a['pairs'] if p not in a['flagged']]==b['pairs'] and
               a['after']==b['before'],'Unpredicted compiled result')
    return len(new)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path)
    p.add_argument('--save',action='store_true')
    p.add_argument('--edges',type=Path,default=HERE/'v43-edges.jsonl')
    args=p.parse_args()
    rows=read_lines(HERE/'maps.jsonl')
    path=HERE/'v43.json'
    if args.run:
        actual=collect(args.run,rows)
        actual['totals']=verify(rows,actual['cases'])
        if args.save:
            bench.put(path,actual)
        else:
            before=read(path)
            for key,case in actual['cases'].items():
                ensure(before['cases'][key]['sha256']==case['sha256'],key+' trace changed')
    saved=read(path)
    totals=verify(rows,saved['cases'])
    ensure(totals==saved['totals'],'Totals changed')
    print('Extra controls',edges(args.edges))
    for split in ('evaluation','development'):
        print(split,dict(totals[split]))


if __name__=='__main__':
    main()
