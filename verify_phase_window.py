"""Read the recorded 60/30 evidence using only the Python standard library."""
from collections import Counter
from pathlib import Path
import json
import sys


def verify(path):
    report = json.loads(Path(path).read_text())
    groups, summarized, seen = {}, {}, set()
    for r in report['rows']:
        mode = r['mode']
        group = r['group']
        key = (group,r['scene'],r['crf'],mode)
        assert key not in seen
        seen.add(key)
        assert mode in ('even','odd','all','single','switch','unrelated','clock')
        original = {tuple(p) for p in r['proposed']}
        checked = {tuple(p) for p in r['checked']}
        assert checked <= original
        assert len({j for i,j in original}) == len(original) == len(r['proposed'])
        assert len(checked)==len(r['checked'])
        assert all(4<=j<36 and i in (2*j,2*j+1) for i,j in original)
        valid = mode not in ('clock','unrelated')
        truth = {(2*j+int(mode=='odd' or (mode=='switch' and j>=20)),j)
                 for j in range(40)} if valid else set()
        altered = set(range(40)) if mode in ('all','unrelated') else {20} if mode=='single' else set()
        assert r['timing']==len(truth) and r['exact']==40-len(altered)
        assert 0<=r['matched']<=r['exact'] and 0<=r['wrong']<=40-r['matched']
        assert len((original-checked)&truth)==r['lost']
        for points,correct,error,mixed in ((original,'located','off_time','on_modified'),
                                           (checked,'kept','errors','kept_modified')):
            assert r[correct]==len(points & truth) and r[error]==len(points-truth)
            assert r[mixed]==sum(j in altered for i,j in points & truth)
        stats = {k:v for k,v in r.items() if type(v) is int and k!='crf'}
        summarized.setdefault(group+'_'+mode,Counter()).update(dict(stats,clips=1))
        if valid:
            groups.setdefault(group,Counter()).update(dict(stats,clips=1))
        else:
            assert not original
    assert len(seen)==140 and report['totals']==summarized
    expected = {'fixed':(1600,887,3,879,0,8,191,1272,98,27),
                'fresh':(1200,860,0,860,0,0,184,954,255,50),
                'holdout':(1200,530,0,530,0,0,99,954,4,0)}
    assert groups.keys()==expected.keys()
    for k,v in groups.items():
        assert tuple(v[t] for t in ('timing','located','off_time','kept','errors','lost',
                                    'kept_modified','exact','matched','wrong'))==expected[k]
        print(k,dict(v))
    print('Total for compatible clocks',dict(sum(groups.values(),Counter())))


if __name__ == '__main__':
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('Run python3 verify_phase_window.py phase-window.json')
    verify(sys.argv[1])
