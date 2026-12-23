# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit the saved same-clock trials, native output identities and veto projections."""
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
challenge = runpy.run_path(str(HERE/'sync-challenge.py'))
local,ensure,read = (challenge[k] for k in ('local','ensure','read'))
screen = local['screen']
flank = screen['pairs']['flank']


def verify_maps():
    result = read('flank-results.json')
    ensure(flank['summarize'](result['cases'])==result['totals'],'Window trial totals')
    counts=result['totals']
    ensure([counts[k]['trials'] for k in ('original','encoded','isolated','center','codec')]==
           [2,6,6,24,18],'Missing trials')
    ensure(all(not r['lost'] for r in counts.values()),'Lost prior pair')
    print('Window experiment',counts)
    maps=read('paired-edits.json')
    ensure(maps.keys()==result['cases'].keys(),'Missing recipes')
    for name,rows in maps.items():
        ensure(set(rows)=={'original','first','second','both','first-only','second-only','both-only'},
               'Missing edit')
        measured,=[r for r in result['cases'][name]
                   if (r['group'],r['key'],r['variant'])==('codec','Y6','Y')]
        ensure(measured['before']==rows['both']['map_digest'] and
               measured['prior_wrong']==rows['both']['wrong'],'Different original output')
        for r in rows.values():
            ensure(all('sync' in r['stages'][i-11] for i,j in r['wrong']),'Wrong stage')
            ensure(r['wrong']==[p for p in r['excluded'] if r['returned'][p[0]-11]],'Wrong identity')
        ensure(rows['both-only']['changed']==rows['both']['changed'],'Different centers')
    for group in (('original','second'),('first','both','first-only','second-only','both-only')):
        subset=[r for rows in maps.values() for k,r in rows.items() if k in group]
        print(len(subset),'native maps',sum(r['correct'] for r in subset),'correct',
              sum(r['eligible'] for r in subset),'eligible',sum(len(r['wrong']) for r in subset),'wrong')
    return maps


def verify_screens(maps):
    focus=read('sync-screen.json')
    ensure(screen['summarize'](focus['cases'],maps)==focus['totals'],'Different targeted totals')
    cost=read('sync-cost.json')
    ensure(len(cost['cases'])==39 and local['cost']['totals'](cost['cases'])==cost['totals'],
           'Different development losses')
    data=read('sync-local.json')
    ensure(local['tally'](data)==data['totals'],'Different local results')
    print('Initial screens',focus['totals'],cost['totals'])
    positives=[r for name,group in data['targeted'].items() for label,rows in group.items()
               for r in rows if r[:2] in maps[name][label]['wrong']]
    negatives=[r for rows in data['development'].values() for r in rows]
    ensure(len(positives)==4 and focus['totals']['withheld'][2]==[0,4],'Wrong candidate set')
    for test in (local['allow'],challenge['fitted']):
        print(test.__name__,sum(map(test,positives)),'caught',sum(map(test,negatives)),'lost')
    controls=read('sync-challenge.json')
    ensure(len(controls['cases'])==5 and challenge['tally'](controls['cases'])==controls['totals'],
           'Different fresh controls')
    for group in controls['cases'].values():
        ensure([(r['crf'],len(r['edits'])) for r in group]==
               [(q,n) for q in (18,28,32) for n in (0,2)],'Different settings')
    print('Additional controls',controls['totals'])
    verified=read('sync-native.json')
    ensure(verified.keys()==controls['cases'].keys(),'Different verification cases')
    distinct=set()
    identical=[]
    for name,rows in controls['cases'].items():
        for k,(row,proof) in enumerate(zip(rows,verified[name],strict=True)):
            ensure(row['map_digest']==proof['map_digest'],'Different native result')
            ensure(all(i==j and i in row['edits'] for i,j in row['wrong']),'Timing error')
            label=name+'-'+str(k)
            if k%2 and row['sha256']==rows[k-1]['sha256']:
                identical.append((name,row['crf']))
                label=name+'-'+str(k-1)
            ensure(proof['verified_by']==label,'Wrong reuse')
            distinct.add(label)
    ensure(len(distinct)==27 and len(identical)==3,'Verification coverage')
    print('Distinct native checks',len(distinct),'identical deliveries',identical)


if __name__=='__main__':
    verify_screens(verify_maps())
