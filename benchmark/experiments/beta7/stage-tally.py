# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reconcile saved stage traces with the original control maps and the native checks."""
from collections import Counter
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
f = runpy.run_path(str(HERE/'neighbor-focus.py'))
read, ensure = f['read'], f['ensure']


def stages():
    trials, trace = read('rival-isolate.json'), read('stage-results.json')
    ensure(trials.keys()==trace.keys(),'Missing traces')
    causes, sites, direct = Counter(), set(), set()
    for name, group in trials.items():
        ensure(group.keys()==trace[name].keys(),'Missing substitution')
        for key, original in group.items():
            row = trace[name][key]
            ensure(row['after']==original['map_digest'] and
                   [t[:2] for t in row['lost']]==original['lost'],'Different isolated output')
            windows = iter(row['windows'])
            for (i,j,before,after),(clean,changed) in zip(row['lost'],row['checks'],strict=True):
                sites.add((name,i,j))
                ensure('final' in before and 'final' not in after,'Expected lost output')
                if 'sync' in before:
                    old, new = next(windows)
                    ensure(row['initial_same'] and row['hints_same'] and i==j==11 and
                           1 in old['winner'] and 1 not in new['winner'],'Same-clock evidence changed')
                    causes['same-clock']+=1
                elif 'local_temporal' in before and 'local_temporal' not in after:
                    ensure({1,5,6,8,9,10}<=set(clean),'Unknown prior decision')
                    if changed==[1]:
                        ensure(2 not in clean and {3,4}<=set(clean),'Expected two-sided support')
                        causes['support']+=1
                    else:
                        ensure({1,2,5,6,8}<=set(changed) and 2 in clean and
                               len({9,10}&set(changed))==1,'Expected one failed transition')
                        causes['incoming' if 9 not in changed else 'outgoing']+=1
                        direct.add((name,key,i,j))
                else:
                    raise ValueError('Unknown stage')
            ensure(next(windows,None) is None,'Extra window')
    ensure(causes=={'same-clock':6,'support':7,'incoming':4,'outgoing':9} and
           len(sites)==18,'Unexpected counts')
    print('Losses',sum(causes.values()),'distinct sites',len(sites),dict(causes))
    return direct, sites


def compare(mode, direct, sites):
    trial = read('neighbor-'+mode+'.json')
    focused = read('neighbor-focus-'+mode+'.json')
    ensure(f['trial']['summarize'](trial['cases'])==trial['totals'],'Trial totals')
    ensure(f['summarize'](focused['cases'])==focused['totals'],'Challenge totals')
    trace = read('stage-results.json')
    prior = {k:read('rival-'+n+'.json') for k,n in
             [('isolated','isolate'),('encoded','actual'),('targeted','strict')]}
    recovered, probes, maps = set(), set(), {}
    def add(name,key,row,digest):
        code = key.split('/')[0],name,key
        ensure(code not in maps,'Duplicate')
        maps[code] = dict(eligible=row['eligible'],correct=row['correct'],map_digest=digest)
    for name,tests in trial['cases'].items():
        for key,row in tests.items():
            kind,_,label = key.partition('/')
            if kind!='original':
                history = prior[kind][name]
                r = history['trials'][int(label)] if kind=='targeted' else history[label]
                ensure(row['prior']==r['correct'] and row['eligible']==r['eligible'] and
                       not r['wrong'] and all(p in r['lost'] for p in row['recovered']),'Prior score')
                if not row['gained']:
                    ensure(r['map_digest']==row['map_digest'],'Changed map')
            if kind=='isolated':
                ensure(trace[name][label]['before']==tests['original']['map_digest'],
                       'Inconsistent unmodified map')
                recovered.update((name,label,i,j) for i,j in row['recovered'])
            ensure(row['recovered']==row['gained'] and not row['wrong'] and not row['lost'],
                   'Unexpected new pair or loss')
            add(name,key,row,row['map_digest'])
    ensure(recovered<=direct and len(recovered)=={'plain':13,'color':11}[mode],'Unexplained retry')
    for name,records in focused['cases'].items():
        for r in records:
            i,j = r['site']
            probes.add((name,i,j,r['variant']))
            ensure([i,j] in prior['isolated'][name][r['change']]['lost'],'Invalid probe')
            add(name,'focus/'+r['change']+'-'+str(i)+'-'+r['variant'],r,r['after'])
    ensure(probes=={(*coord,label) for coord in sites for label,_,_ in f['LEVELS']},'Probe coverage')
    for group, result in trial['totals'].items():
        print(mode,group,result)
    print(mode,'targeted center changes',focused['totals']['all'])
    return maps, {(n,i,j) for n,_,i,j in recovered}


def main():
    direct, sites = stages()
    compare('plain',direct,sites)
    maps, winners = compare('color',direct,sites)
    saved = read('neighbor-native.json')
    actual = {(group,name,label):row for group,records in saved.items()
              for name,tests in records.items() for label,row in tests.items()}
    ensure(maps==actual and len(maps)==174,'Native evidence differs')
    print('Verified native predictions',len(actual))
    a,b = [read('neighbor-focus-'+mode+'.json') for mode in ('plain','color')]
    def baseline(r):
        return [r[k] for k in ('digest','before','prior','prior_wrong','eligible','variant','site','change')]
    for name,tests in a['cases'].items():
        ensure(list(map(baseline,tests))==list(map(baseline,b['cases'][name])),'Different controls')
    ensure(a['totals']['all']['added_wrong']==25 and not b['totals']['all']['wrong']
           and not b['totals']['all']['lost'],'Center results')
    stress = read('neighbor-stripes.json')
    ensure(f['summarize'](stress['cases'])==stress['totals'],'Stress totals')
    for label in ('flat-Y4','bars-Y8','bars-Cb8','bars-Cr8'):
        checked = {(n,*r['site']) for n,records in stress['cases'].items()
                   for r in records if r['variant']==label}
        ensure(checked==winners and stress['totals'][label]['trials']==len(winners),'Incomplete control')
        print(label,stress['totals'][label])
    print('Fresh changes at winning sites',stress['totals']['all'])
    ensure(stress['totals']['all']['added_wrong']==27 and not stress['totals']['all']['lost'],
           'Wrong stress counts')
    third = read('neighbor-magnitude.json')
    ensure(f['trial']['summarize'](third['cases'])==third['totals'],'Magnitude totals')
    for group,tests in third['totals'].items():
        ensure(tests['cases']==read('neighbor-color.json')['totals'][group]['cases'] and
               tests['correct']==tests['prior'] and not any(tests[k] for k in ('lost','gained','wrong')),
               'Changed original result')
    peaks = read('neighbor-range.json')
    records = {(n,*r['site']):r for n,rows in peaks.items() for r in rows}
    ensure(set(records)==winners,'Different center samples')
    for name,rows in stress['cases'].items():
        for r in rows:
            peak = records[(name,*r['site'])]
            ensure((r['variant'] in peak['wrong'])==bool(r['wrong']),'Probe mismatch')
    runpy.run_path(str(HERE/'neighbor-range.py'))['summarize'](peaks)


if __name__=='__main__':
    main()
