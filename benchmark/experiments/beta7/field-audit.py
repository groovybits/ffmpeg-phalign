# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check recorded stages, safety failures and no-regression containment without media."""
from collections import Counter
from pathlib import Path
import json
import runpy

HERE = Path(__file__).resolve().parent
screen = runpy.run_path(str(HERE/'field-screen.py'))
ensure, baseline, f, audit = (screen[k] for k in ('ensure','r','f','audit'))


def check():
    raw,review,measured = (json.loads((HERE/('field-'+key+'.json')).read_bytes())
                           for key in ('swap','review','screen'))
    f['tally'](raw)
    baseline['tally'](raw,review)
    screen['tally'](measured,review)
    expected = {'evaluation':(326,229,116),'development':(395,249,176)}
    counts = {name:Counter() for name in expected}
    for name,row,fixed in audit['ledger']():
        if name not in raw:
            continue
        hints,offered = f['propose'](raw[name],fixed)
        if not hints:
            continue
        result = review['cases'][name]
        confirmed = set(map(tuple,result['confirmed']))
        kept = set(map(tuple,result['kept']))
        ensure(len(confirmed)==len(result['confirmed']) and len(kept)==len(result['kept']),
               'Repeated coordinate')
        ensure(confirmed<=hints and kept<=confirmed&offered,'Unconfirmed return')
        ensure(len(result['passes'])==2 and all(len(v['map_digest'])==64 and
               len(confirmed)<=v['inside']<=len(hints) for v in result['passes']),'Review passes')
        # Independent check for six consecutive supported coordinates in both orders.
        starts = {i for i,j in confirmed if j==i+1 and (j,i) in confirmed}
        ready = {(i,j) for i,j in kept if {min(i,j)+t for t in (-2,0,2)}<=starts}
        scores = measured['cases'][name]
        ensure(ready=={(i,j) for i,j,x,y in scores} and
               all(0<=s<=96*255 for i,j,x,y in scores for s in (x,y)),'Window evidence')
        passed = screen['accepted'](scores)
        truth = f['fc'].validate_truth(row)
        ensure(hints<=truth and not fixed&offered and audit['ordered'](fixed|offered) and
               passed<=kept<=offered<=truth,'Invalid coordinate or change to prior map')
        counts[row['split']].update(a=len(offered),b=len(kept),c=len(passed))
    ensure(all(tuple(counts[k][x] for x in 'abc')==expected[k] for k in counts),'Totals changed')
    tests = measured['controls']
    ensure(set(tests)=={'positive','changed_patch','smaller','striped','cb','cr'},'Controls')
    ensure(all(not review['controls'][name]['kept']
               for name in ('shared_strip','repeat','near_repeat','chroma')),'Negative control')
    for tag,test in tests.items():
        kept = screen['accepted'](test['scores'])
        ensure(kept<=set(map(tuple,test['offers'])),'Added a control pair')
        ensure(((8,9) in kept)==(tag!='changed_patch'),'Changed result for '+tag)
    print('Verified ordered proposals and reproduced four unsafe edited centers.')


if __name__=='__main__':
    check()
