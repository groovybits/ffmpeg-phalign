# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit edit labels, measurement coverage, alerts and stage counts without video files."""
from collections import Counter, defaultdict
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
LIMIT = 3*96


def read(name):
    return json.loads((HERE/(name+'.json')).read_bytes())


def check(test, reason):
    if not test:
        raise ValueError(reason)


def verify_peak(p):
    x,y,b,l,r,n,t,score = p
    check(0<=x<=244 and 0<=y<=136 and x%4==y%4==0, 'Grid')
    check(0<=n<=96 and 0<=t<=288*255 and 0<=min(l,r)<=max(l,r)<=96*255, 'Range')
    expected = max(0,abs(b)-max(0,l-96,r-96)) if n>=72 else 0
    check(score==expected, 'Wrong score')
    return score>LIMIT


def alerts(row):
    return {k for k,p in row['peaks'].items() if verify_peak(p)}


def audit(data):
    trials = read('sync-challenge')['cases']
    proof = read('sync-native')
    check(trials.keys()==data.keys()==proof.keys(), 'Missing sources')
    stages, levels, textures = (defaultdict(Counter) for _ in range(3))
    for name,rows in data.items():
        check(len(rows)==len(trials[name])==len(proof[name])==6, 'Missing trial')
        for k,row in enumerate(rows):
            raw = trials[name][k]
            check(raw['map_digest']==row['map_digest']==proof[name][k]['map_digest'], 'Native map')
            check(raw['crf']==row['crf'] and row['accepted']==sum(row['origins'].values())
                  ==raw['accepted'] and row['checked']<=row['accepted'], 'Trial size')
            check(set(map(str,raw['edits']))==set(row['edits']), 'Wrong sites')
            check(set(row['old'])=={i for i,j,*v in raw['flags'] if max(v)*8<36864}, 'Prior screen')
            check(set(row['peaks'])==set(map(str,row['old']))|alerts(row),'Missing prior alert')
            if k%2==0:
                continue
            v = levels[row['crf']]
            before,after = alerts(rows[k-1]), alerts(row)
            v.update(clean_checked=rows[k-1]['checked'],edited_checked=row['checked'],
                     clean=len(before),edited=len(after),extra=len(after-before),gone=len(before-after),
                     eligible_alert=len(after-row['edits'].keys()))
            for j,e in row['edits'].items():
                stage = e['stage']
                if not stage:
                    check(not e['supported'] and [int(j),int(j)] not in raw['wrong'],'Missing return')
                    continue
                check(stage in row['origins'] and [int(j),int(j)] in raw['wrong'] and
                      e['supported'] and (int(j) in raw['unchanged'])==(e['changed']==0),'Stage')
                same = raw['sha256']==trials[name][k-1]['sha256']
                identity = ('delivery' if same else 'local' if e['changed'] else
                            'elsewhere' if e['other'] else 'frame')
                check(identity==e['identity'], 'Wrong identity class')
                stages[stage][identity] += 1
                peak = e['peak']
                check(verify_peak(peak)==(j in after),'Missing peak')
                if j in after:
                    check(row['peaks'][j]==peak,'Peak value')
                for item in ('bias','target'):
                    p = e[item]
                    verify_peak(p)
                    check(0<=p[0]-e['x']<=4 and 0<=p[1]-e['y']<=4,'Outside target')
                localized = verify_peak(e['target'])
                if localized:
                    check(e['target']==peak and peak[2]*e['net']<0,'Peak or direction disagrees')
                v.update(returned=1,local=int(identity=='local'),located=int(localized),
                         off_target=int(j in after and not localized))
                if identity=='local':
                    _,_,bias,left,right,_,texture,_ = e['bias']
                    band = 'low' if texture<=4*288 else 'mid' if texture<=12*288 else 'high'
                    carry = 2*max(left,right)>=abs(bias) and bias!=0
                    textures[band].update(local=1,located=int(localized),persistent=int(carry))
    return stages,levels,textures


if __name__=='__main__':
    data = read('identity')
    stages,levels,textures = audit(data)
    check(sum(sum(v.values()) for v in stages.values())==28, 'Original errors')
    check(sum(v['local'] for v in levels.values())==18, 'Changed count')
    for group in (stages,levels,textures):
        for k,v in sorted(group.items()):
            print(k,dict(v))
    for r in data['portrait-quiet.avc'][-2:]:
        print('Portrait Quiet, old alerts still raised',sorted(set(map(str,r['old']))&alerts(r)))
