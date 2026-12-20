"""Check a recorded two-phase search against generated source indices."""
from collections import Counter
import json
from pathlib import Path
import sys


def verify(filename, cadence):
    report = json.loads(Path(filename).read_text())
    controls = json.loads(Path(cadence).read_text())['rows']
    even = {(v['scene'], v['crf']):v for v in controls if v['pattern']=='even'}
    assert len(even) == 20
    expected = {'clean': (1600,257,0,1150,0), 'single': (1560,249,5,1129,29),
                'weak': (0,0,164,0,1215)}
    keys = ('eligible', 'prior', 'wrong', 'gained', 'false')
    groups = {}
    seen = set()
    for item in report['rows']:
        phase, mode, gains = item['parity'], item['mode'], item['additions']
        case = (item['scene'], item['crf'])
        assert case in even and phase in (0,1) and mode in expected
        assert (case,phase,mode) not in seen
        seen.add((case,phase,mode))
        assert item['eligible'] == {'clean':40,'single':39,'weak':0}[mode]
        assert len(set(map(tuple,gains))) == len(gains) == item['gained']+item['false']
        assert all(i==2*j+phase and 0<=j<40 for i,j in gains)
        assert item['false'] == sum(mode=='weak' or (mode=='single' and j==20) for i,j in gains)
        assert item['gained'] + item['prior'] <= item['eligible']
        if gains:
            assert item['support'][phase]>=6 and item['support'][1-phase]==0
        if mode=='clean' and phase==0:
            assert even[case]['correct']==item['prior'] and even[case]['wrong']==item['wrong']
        group = groups.setdefault(f'{mode}_{phase}', Counter())
        group.update({k:item[k] for k in keys})
        group['clips'] += 1
    assert len(seen) == 120 and report['totals'] == groups
    for mode, values in expected.items():
        total = groups[mode+'_0'] + groups[mode+'_1']
        assert tuple(total[k] for k in keys) == values
        assert sum(bool(r['additions']) for r in report['rows'] if r['mode']==mode) == 38
        print(mode, dict(total))


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit('Run python3 verify_stride.py stride.json tile-cadence.json')
    verify(*sys.argv[1:])
