"""Check the recorded, generated frame indices without FFmpeg or NumPy."""
import json
from pathlib import Path
import sys


def verify(samples, oracle):
    cases = json.loads(Path(samples).read_text())
    hashes = json.loads(Path(oracle).read_text())
    types = ('flat', 'random', 'linear', 'area')
    assert sum(hashes[t]['total'] for t in types) == 4608
    assert all(hashes[t]['different'] == hashes[t]['differing_bits'] == 0 for t in types)
    assert hashes['different_after_resize'] == 113
    assert len(cases) == 16
    for case in cases.values():
        a, b = case['source'], case['output']
        assert len(case['rows']) == len(b['pts'])
        for j, row in enumerate(case['rows']):
            assert row['output'] == j and row['output_pts'] == b['pts'][j]
            if 'source' in row:
                assert a['pts'][row['source']] == row['source_pts']
                assert 'timing_only' not in row
            else:
                assert row['relation'] in ('unresolved', 'ambiguous')
        for skip in case['skipped_in_map']:
            i = skip['source']
            j, k = skip['between_outputs']
            assert k == j + 1 and case['rows'][j]['source'] < i < case['rows'][k]['source']
            assert a['pts'][i] == skip['source_pts']
    skips = repeats = 0
    for name, method in [('60-30-0', 'truncated'), ('60-30-1', 'rounded'),
                         ('60-24-0', 'identical'), ('24-30-0', 'rounded'),
                         ('30-60-0', 'identical')]:
        a, b, phase = map(int, name.split('-'))
        doc = cases[name]
        rows = doc['rows']
        expected = [j*a//b + phase for j in range(2*b)]
        assert [r['source'] for r in rows] == expected
        assert all(r['relation'] == method for r in rows)
        missing = sorted(set(range(expected[0], expected[-1]+1)) - set(expected))
        assert [s['source'] for s in doc['skipped_in_map']] == missing
        assert set(doc['unassigned_source']) == set(range(2*a))-set(expected)-set(missing)
        again = [j for j in range(1, len(rows)) if expected[j] == expected[j-1]]
        assert [r['output'] for r in rows if 'repeat_after' in r] == again
        assert all(rows[j]['repeat_after'] == j-1 for j in again)
        skips += len(missing)
        repeats += len(again)
    assert (skips, repeats) == (188, 72)
    for name in ('native', 'noise', 'rational'):
        case = cases[name]
        expected = [2*j + int(name != 'rational' and j%3 == 2) for j in range(60)]
        assert [r['source'] for r in case['rows']] == expected
        assert all(r['relation'] == 'grid-2x2' for r in case['rows'])
        if name != 'rational':
            assert case['cadence']['offset_cycle'] == [0, 0, 1]
        assert [s['source'] for s in case['skipped_in_map']] == sorted(
            set(range(expected[-1]+1))-set(expected))
    assert [(r['output'], r['timing_only']) for r in cases['damaged']['rows']
            if r['relation'] == 'unresolved'] == [(15, 30), (25, 50), (35, 71)]
    switch = cases['phase-change']
    assert [r['source'] for r in switch['rows']] == [2*j + int(j >= 30) for j in range(60)]
    assert [s['source'] for s in switch['skipped_in_map'] if s['between_outputs'] == [29,30]] == [59,60]
    assert [r.get('timing_only') for r in cases['modified']['rows'] if 'source' not in r] == [13,20]
    assert all(r['relation'] == 'shift-compatible' for r in cases['expand']['rows'])
    assert cases['insert']['rows'][21]['relation'] == 'unresolved'
    assert not cases['reorder']['ordered'] and not cases['reorder']['skipped_in_map']
    assert all(r['relation'] == 'unresolved' for r in cases['lossy']['rows'])
    tie = cases['tie']['rows'][8]
    assert tie['candidates'] == [16,17] and tie['timing_only'] == 16 and 'source' not in tie
    print('16 cases, 188 skips and 72 repeats in five rate tests, 180/180 FFmpeg conversions, 4608 hashes')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 3:
        sys.exit('Enable assertions and pass the sample and OpenCV reports')
    verify(*sys.argv[1:])
