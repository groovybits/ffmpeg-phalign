# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check saved coverage, decisions and known maps. Regeneration verifies the actual pixels."""
from pathlib import Path
import json
import runpy

HERE = Path(__file__).resolve().parent
trial = runpy.run_path(str(HERE/'history-trial.py'))
gate, ensure, read = (trial[k] for k in ('gate','ensure','read'))


def verify(saved):
    stripes = read('neighbor-stripes.json')['cases']
    isolates = read('rival-isolate.json')
    measured = read('neighbor-native.json')['isolated']
    known = read('neighbor-color.json')['cases']
    cases = saved['cases']
    ensure(set(cases)==set(stripes),'Development cases changed')
    seen = set()
    for name,rows in cases.items():
        sites = {tuple(r['site']) for r in stripes[name]}
        ensure(sites=={tuple(p) for p in known[name]['isolated/Y56']['gained']},'Different selected sites')
        expected = {('clean','original',())}
        for p in sites:
            expected.update(('stripes',k,p) for k,_,_ in trial['bars']['PROBES'])
            for kind,patterns in [('mild',('flat3','rows4')),('fresh',('check5','line7'))]:
                expected.update((kind,k+'-'+c,p) for k in patterns for c in ('Y','Cb','Cr'))
        for r in rows:
            kind,tag,site = r['kind'],r['variant'],tuple(r['altered'] or [])
            expected.remove((kind,tag,site))
            ensure(r['change']=='Y56','Unexpected original substitution')
            digest = r['digest']
            ensure((name,digest) not in seen,'Repeated control in same case')
            seen.add((name,digest))
            trace = isolates[name][r['change']]
            if kind=='clean':
                ensure(r['before']==trace['map_digest'] and digest==trace['sha256'] and
                       r['after']==measured[name]['isolated/Y56']['map_digest'] and
                       r['prior']==trace['correct'],'Original map mismatch')
            if kind=='stripes':
                prior = next(t for t in stripes[name] if tuple(t['site'])==site and t['variant']==tag)
                ensure(all(r[k]==prior[k] for k in ('before','after','prior','digest','eligible')),
                       'Changed stripe data')
            ensure(r['eligible']==trace['eligible']-int(bool(site)),'Wrong denominator')
            proposed = set()
            for p in r['proposals']:
                ij = tuple(p['site'])
                ensure(ij not in proposed,'Duplicate proposal')
                proposed.add(ij)
                ensure(p['valid']==(ij!=site) and ij in sites,'Unexpected proposal or truth label')
                supports = p['anchors']
                ensure(bool(supports)==bool(p['peaks']),'Missing context')
                if supports:
                    shifts = [u-ij[0] for u,v in supports]
                    ensure(len(shifts)==4 and shifts==sorted(set(shifts)) and
                           -12<=shifts[0] and shifts[1]<0<shifts[2] and shifts[3]<=12 and
                           shifts==[v-ij[1] for u,v in supports] and list(site) not in supports,
                           'Unusable supports')
                    ensure(len(p['peaks'])==3 and all(len(v)==7 and
                           all(0<=x<=255*64 for x in v[:5]) and 0<=v[6]<=v[5]<=64
                           for v in p['peaks']),'Invalid scaled measurements')
        ensure(not expected,'Missing trials')
    totals = trial['summary'](cases)
    ensure(totals==saved['totals'] and len(seen)==133,'Totals differ')
    ensure(totals['stripes']['retry']==[24,27],'Different prior challenge')
    return totals


def verify_lines(source, extra, line):
    ensure(extra['source']==line['a']['checksum'](source),'Different square results')
    ensure(extra['totals']==line['summarize'](source,extra['lines']),'Wrong directional totals')
    survivors=set()
    for name,rows in source['cases'].items():
        for row,lines in zip(rows,extra['lines'][name],strict=True):
            for p,v in zip(row['proposals'],lines,strict=True):
                if line['passes'](p['peaks'],v)['combined']:
                    ensure(p['valid'],'Prior error survived')
                    survivors.add((name.split('.')[0],*p['site']))
    ensure(len(survivors)==1,'Different surviving sources')
    print('Line screen',extra['totals'],'surviving coordinates',sorted(survivors))


def verify_pressure(source, pressure, check):
    ensure(check['summarize'](pressure['cases'])==pressure['totals'],'Wrong pressure totals')
    ensure(source['cases'].keys()==pressure['cases'].keys(),'Different comparisons')
    originals=read('rival-actual.json')
    native=read('neighbor-native.json')['encoded']
    for name,rows in pressure['cases'].items():
        sites = {tuple(p['site']) for p in source['cases'][name][0]['proposals']}
        expected = {('encoded',(),None)}
        expected.update((k,ij,c) for k in check['SHAPES'] for ij in sites for c in range(3))
        for r in rows:
            site = tuple(r['site'] or [])
            expected.remove((r['kind'],site,r['plane']))
            original = originals[name]['Y56']
            ensure(r['eligible']==original['eligible']-int(bool(site)) and not r['prior_wrong'],
                   'Prior score')
            if not site:
                ensure(r['before']==original['map_digest'] and
                       r['after']==native[name]['encoded/Y56']['map_digest'],'Encoded map differs')
            for p in r['proposals']:
                point = tuple(p['site'])
                ensure(point in sites and p['valid']==(site!=point),'Wrong delivery identity')
                ensure(len(p['anchors'])==4 and len(p['lines'])==3,'Missing measurement')
        ensure(not expected,'Unexpected sample count')
    print('Further trials',pressure['totals'])


if __name__=='__main__':
    source = read('history-results.json')
    totals = verify(source)
    for key in ('clean','stripes','mild','fresh'):
        print(key,json.dumps(totals[key],sort_keys=True))
    check = runpy.run_path(str(HERE/'history-pressure.py'))
    verify_lines(source,read('history-lines.json'),check['line'])
    verify_pressure(source,read('history-pressure.json'),check)
