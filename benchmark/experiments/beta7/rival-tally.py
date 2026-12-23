# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify the saved evidence with the clock diagnostic. Reads no video."""
from collections import Counter
from pathlib import Path
import argparse
import json
import runpy
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
a = runpy.run_path(str(HERE/'vote-audit.py'))
ensure, budget = a['ensure'], a['budget']


def read(name):
    return json.loads((HERE/name).read_bytes())


def stages(values):
    n, ratio, near, robust, margin, patch, line = values
    ensure(0 <= n <= 8 and 0 <= line <= 7, 'Invalid context')
    ensure(all(x in (0,1) for x in values[1:6]), 'Invalid decision')
    ensure(ratio <= near and margin <= robust <= near and (not robust or n>=4), 'Bad rank')
    screened = int(robust and not patch)
    return dict(clock=1, ratio=ratio, nearest=near, robust=robust, screened=screened,
                filtered=int(screened and not line), margin_line=int(margin and not patch and not line),
                ratio_line=int(screened and ratio and not line))


def fixed(index, split, suffix):
    old, new = read('votes-'+suffix+'.json'), read('rival-'+suffix+'.json')
    ensure(a['summary'](old['cases'],split)==old and a['rivals'](new['cases'],split)==new, 'Totals')
    expected = {k for k,(r,_,p) in index.items() if r['split']==split and p and
                budget['fc'].category(r['case']) in ('edits','compression')}
    ensure(expected==old['cases'].keys()==new['cases'].keys(), 'Case set')
    result = Counter()
    selected = {}
    prior_counts = read('hole-counts.json')
    for key in sorted(expected):
        row, accepted, phase = index[key]
        votes, ranks = old['cases'][key], new['cases'][key]
        ensure(ranks['group']==votes['group']==budget['fc'].category(row['case']),'Category')
        ensure(set(phase)<=budget['fc'].validate_truth(row)-accepted,'Not an eligible miss')
        ensure(sum(v['first']<0 for v in votes['rows'])==prior_counts[key],'Prior result')
        for ij, v, r in zip(phase,votes['rows'],ranks['rows'],strict=True):
            counts = stages(r)
            result.update(counts)
            if counts['screened']:
                selected.setdefault(key,(ij,r))
            if v['first']<0:
                result['previous'] += 1
                for stage in ('screened','filtered','ratio_line'):
                    result[stage+'_overlap'] += counts[stage]
    print(split,'vote flags',old['counts']['all'])
    print(split,'rank stages',dict(result))
    return selected


def controls(rows):
    counter = read('counter-results.json')
    ensure(len(rows)==len({r['name'] for r in rows})==24, 'Control count')
    for key in ('native','web'):
        sums = [Counter(),Counter()]
        for c, d in zip(counter,rows,strict=True):
            ensure(c['name']==d['name'],'Control ID')
            target = 27 if c['name'].startswith('left-') else 65
            coords = [r[:2] for r in d[key]]
            ensure(all(i<x and j<y for (i,j),(x,y) in zip(coords,coords[1:])), 'Invalid order')
            for i,j,*values in d[key]:
                original = j if j<27 else target if j==27 else j+38
                ensure(i==original and 0<=j<55, 'Unrelated index error')
                sums[(i,j)==(c['i'],c['j'])].update(stages(values))
        print('24 controls',key,'correct / wrong',*[dict(t) for t in sums])


def forced(edits, chosen):
    ensure(edits.keys()==chosen.keys() and len(chosen)==14,'Changed selection')
    for key in ('Y6','Y18','Cr17','Y56'):
        totals = Counter()
        for name, trial in edits.items():
            ensure((tuple(trial['ij']),trial['clean'])==chosen[name],'Not first screened site')
            c = trial['edits'][key]
            ensure(bool(c['peak'])==bool(c['inside'])<=c['center']<=c['whole'],'Visibility')
            q = stages(c['result'])
            totals.update(q)
            totals.update(whole=int(c['whole']),center=int(c['center']),inside=int(c['inside']>0),
                          filtered_inside=int(q['filtered'] and c['inside']>0),
                          clean=stages(trial['clean'])['filtered'])
        print('frozen',key,dict(totals))


def actual(index, edits):
    trials = read('rival-actual.json')
    ensure(trials.keys()==edits.keys(), 'Unexpected fresh cases')
    totals = Counter()
    shifts = {k:Counter() for k in ("Y6","Y18","Cr17","Y56")}
    sums = [Counter(),Counter()]
    for name, group in trials.items():
        row, prior, _ = index[name]
        trial = edits[name]
        changed = tuple(trial['ij'])
        valid = budget['fc'].validate_truth(row)-{changed}
        ensure(group.keys()==trial['edits'].keys(), 'Changed variants')
        for key, record in group.items():
            edit = trial['edits'][key]
            ensure(record['rerun']==edit['whole'], 'Changed dispatch')
            ensure(record['eligible']==len(valid) and prior<=valid, 'Eligibility')
            losses = set(map(tuple,record['lost']))
            ensure(losses<=prior and len(losses)==len(record['lost']), 'Invalid losses')
            ensure(record['correct']==len(prior)-len(losses)+record['gained'], 'Wrong total')
            ensure(not valid.intersection(map(tuple,record['wrong'])), 'Wrong label')
            totals.update(rerun=int(record['rerun']),eligible=len(valid),prior=len(prior),
                          correct=record['correct'],wrong=len(record['wrong']),lost=len(losses),
                          gained=record['gained'],at_site=int(trial['ij'] in record['wrong']))
            displacement = [j-changed[1] for _,j in losses]
            shift = shifts[key]
            shift.update(lost=len(losses),gained=record['gained'],affected=int(bool(losses)),
                         before=sum(t<0 for t in displacement),after=sum(t>0 for t in displacement),
                         near=sum(abs(t)<=4 for t in displacement),far=sum(abs(t)>16 for t in displacement))
            seen = set()
            for i,j,*values in record['proposals']:
                ij = i,j
                ensure(ij not in seen and (ij not in prior or ij in losses), 'Duplicate proposal')
                seen.add(ij)
                bad = ij not in valid
                q = stages(values)
                sums[bad].update(q)
                if ij in losses:
                    shift.update(timing=1,square=q['screened'],line=q['filtered'],ratio_line=q['ratio_line'])
                if ij==changed:
                    totals[key+'_wrong']+=q['screened']
                    totals[key+'_filtered_wrong']+=q['filtered']
                if bad and q['screened']:
                    print('unsafe',name,key,ij,'inside',edit['inside'],'line',values[-1])
    for key,v in shifts.items():
        print('neighbor changes',key,dict(v))
    print('56 maps',dict(totals))
    print('additional correct / wrong',*[dict(t) for t in sums])


def additional(index):
    trials = read('rival-strict.json')
    tests = read('rival-dev.json')['cases']
    chosen = [(k,ij,v) for k,c in tests.items()
              for ij,v in zip(index[k][2],c['rows'],strict=True) if stages(v)['ratio_line']]
    ensure(len(chosen)==len(trials)==2,'Strict selection')
    totals = Counter()
    sums = [Counter(),Counter()]
    for name,site,clean in chosen:
        row, prior, _ = index[name]
        valid = budget['fc'].validate_truth(row)-{site}
        group = trials[name]
        ensure(tuple(group['ij'])==site and group['clean']==clean,'Wrong site')
        expected = {(k,s*n) for k,n in [('Y4',4),('Y6',6),('Cb6',6),('Cr6',6)] for s in (-1,1)}
        ensure(len(group['trials'])==8 and
               {(r['variant'],r['step']) for r in group['trials']}==expected,'Changed trials')
        for r in group['trials']:
            ensure(len(valid)==r['eligible'] and r['correct']==len(prior)+r['gained']-len(r['lost']),
                   'Strict baseline counts')
            totals.update(eligible=len(valid),correct=r['correct'],wrong=len(r['wrong']),
                          gained=r['gained'],lost=len(r['lost']),identical=int(r['identical']),
                          inside=int(r['inside']>0))
            for i,j,*v in r['proposals']:
                bad = (i,j) not in valid
                q = stages(v)
                sums[bad].update(q)
                if (i,j)==site:
                    totals.update(site=1,unsafe=q['ratio_line'],
                                  visible_unsafe=int(r['inside']>0)*q['ratio_line'])
                if bad and q['ratio_line']:
                    print('strict error',name,r['variant'],r['step'],(i,j),r['inside'],r['identical'])
    print('16 challenge maps',dict(totals))
    print('additional correct / wrong',*[dict(t) for t in sums])


def isolation(index, edits):
    observations = read('rival-neighbors.json')
    maps = read('rival-actual.json')
    isolates = read('rival-isolate.json')
    total, isolated = Counter(), Counter()
    identities, hashes, checked = set(), set(), set()
    for name, group in maps.items():
        row, prior, _ = index[name]
        site = tuple(edits[name]['ij'])
        valid = budget['fc'].validate_truth(row)-{site}
        for key, base in group.items():
            points = observations.get(name,{}).get(key,[])
            ensure([v[:2] for v in points]==base['lost'],'Neighbor ledger')
            unchanged = set()
            for i,j,t,n,peak,y,c,l in points:
                ensure(j-site[1]==t and t and (n>0)==(peak>0) and (y+c>0)==(l>0),'Neighbor counts')
                total.update(lost=1,tile_same=int(y+c==0))
                if n==0:
                    ensure(y+c==0,'Thumbnail changed on identical pixels')
                    unchanged.add((i,j))
                    identities.add((name,i,j))
                    total.update(same=1,before=int(t<0),after=int(t>0),adjacent=int(abs(t)==1))
            if not unchanged:
                continue
            test = isolates[name][key]
            checked.add((name,key))
            hashes.add((name,test['sha256']))
            lost, gained = (set(map(tuple,test[k])) for k in ('lost','gained'))
            ensure(lost<=prior and gained<=valid-prior and test['eligible']==len(valid) and
                   test['correct']==len(prior)-len(lost)+len(gained),'Isolated score')
            ensure(not valid.intersection(map(tuple,test['wrong'])),'Isolated wrong labels')
            isolated.update(trials=1,eligible=len(valid),correct=test['correct'],lost=len(lost),
                            wrong=len(test['wrong']),gained=len(gained),reproduced=len(lost&unchanged),
                            reproduced_adjacent=sum(abs(j-site[1])==1 for i,j in lost&unchanged))
    ensure(checked=={(name,key) for name,v in isolates.items() for key in v},'Isolation selection')
    print('45 losses',dict(total),'distinct unchanged positions',len(identities))
    print('center substitution',dict(isolated),'distinct within case',len(hashes))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('clock',type=Path)
    p.add_argument('--controls',type=Path,default=HERE/'rival-controls.json')
    args = p.parse_args()
    with TemporaryDirectory() as folder:
        path = Path(folder)/'example.json'
        first = a['checkpoint'](path,'test',lambda:dict(lost=[(3,2)]))
        again = a['checkpoint'](path,'test',lambda:None)
        ensure(first==again==dict(lost=[[3,2]]),'Fresh and resumed coordinates disagree')
    index = {name:(row,accepted,sorted(offers['phase'])) for name,row,_,accepted,offers
             in budget['inventory'](args.clock)}
    ensure(len(index)==386,'Scope changed')
    chosen = fixed(index,'development','dev')
    fixed(index,'evaluation','eval')
    rows = json.loads(args.controls.read_bytes())
    ensure(rows==read('rival-controls.json'),'Control decisions changed')
    controls(rows)
    edits = read('rival-edits.json')
    forced(edits,chosen)
    actual(index,edits)
    additional(index)
    isolation(index,edits)
