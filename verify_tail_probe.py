"""Recount the tail study from its generated edit schedules and frame maps."""
from collections import Counter
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def schedules():
    reference = list(range(80))
    early = set(range(11, 25)) | {33} | set(range(46, 69))

    def mask(indices):
        return [None if i in indices else i for i in reference]

    for scene in ('dials', 'slats'):
        for start in (71, 72):
            for w in (5, 15):
                yield scene, f'restart_{start}_{w}', 31, mask(early | set(range(start, start+4)))
    edits = {
        'clean': reference, 'drop': reference[:74]+[76, 77, 78, 79],
        'hold': reference[:76]+[76]*4, 'late_copy': reference[:73]+list(range(60, 67)),
        'trim': reference[6:], 'last5': mask({79}), 'last15': mask({79}),
        'late5': mask(range(70, 80)), 'late15': mask(range(70, 80)),
        'restart': mask(early | set(range(75, 79))),
    }
    for scene in ('needle', 'crawl', 'bounce'):
        for case, ids in edits.items():
            for q in (22, 36):
                yield scene, case, q, ids
    yield 'shoal', 'clean', 31, reference
    for scene, q, first, last, trim in [('shoal', 31, 77, 79, 0), ('bounce', 36, 75, 76, 6)]:
        for pattern, start in [('single', last), ('run', first)]:
            for w in (1, 2, 5, 10, 15, 25):
                yield scene, f'{pattern}_{w}', q, mask(range(start, last+1))[trim:]


def ordered(points, n):
    a = b = -1
    for i, j in points:
        assert a < i < 80 and b < j < n
        a, b = i, j


def stages(row):
    tail = row['proposals']
    if tail:
        (a, b), (x, y) = row['shared'][-2:]
        assert 1 <= x-a == y-b <= 8
        for i, j, k in tail:
            assert 1 <= i-x == j-y <= 32 and k in (1, 2, 3)
    runs = [(i, j) for i, j, k in tail if k == 3]
    adjacent = set()
    for point, after in zip(runs, runs[1:]):
        if point[0]+1 == after[0]:
            adjacent.update((point, after))
    yield 'shared', row['shared']
    yield 'native', row['native']
    yield 'motion', [(i, j) for i, j, k in tail]
    yield 'color', [(i, j) for i, j, k in tail if k > 1]
    yield 'phase', runs
    yield 'adjacent', sorted(adjacent)


def recount(rows):
    out = Counter()
    for r in rows:
        ids = r['right']
        n = sum(ids.count(i) == 1 for i in range(80))
        out.update(trials=1, eligible=n)
        for key, points in stages(r):
            ordered(points, len(ids))
            wrong = sum(ids[j] != i for i, j in points)
            repeated = sum(ids[j] == i and ids.count(i) > 1 for i, j in points)
            correct = len(points)-wrong-repeated
            out[key+'_correct'] += correct
            out[key+'_repeat'] += repeated
            out[key+'_wrong'] += wrong
            if key in ('shared', 'native'):
                out[key+'_missed'] += n-correct
    return dict(out)


def visibility(rows, data):
    controls = {}
    identical = false = hidden = changed_at_center = 0
    assert len(data) == len(rows) == 24
    for r, v in zip(rows, data):
        assert all(r[key] == v[key] for key in ('scene', 'case', 'crf'))
        truth = r['right']
        assert set(v['input']) == {str(j) for j, i in enumerate(truth) if i is None}
        for key, size in [('input', 55296), ('decoded', 55296), ('thumbnail', 3072)]:
            for j, amount in v[key].items():
                assert 0 <= int(j) < len(truth) and 0 < amount <= size
        clean, edited = v['control_sha256'], v['edited_sha256']
        assert all(re.fullmatch('[0-9a-f]{64}', h) for h in [clean, edited])
        assert controls.setdefault(v['scene'], clean) == clean
        assert (clean == edited) == (not v['decoded'])
        assert v['thumbnail'].keys() <= v['decoded'].keys()
        if clean == edited:
            assert v['lossless']['decoded'] == v['input']
            assert v['lossless']['thumbnail']
            assert v['lossless']['thumbnail'].keys() <= v['input'].keys()
        else:
            assert v['lossless'] is None
        identical += clean == edited
        for i, j in dict(stages(r))['adjacent']:
            if i != truth[j]:
                assert truth[j] is None
                false += 1
                hidden += clean == edited
                changed_at_center += str(j) in v['decoded']
    print(f'{identical}/24 edited clips decoded identically to their clean controls')
    print(f'{hidden}/{false} wrong adjacent proposals were on these clips')
    print(f'{changed_at_center}/{false-hidden} other wrong proposals had changed center pixels')


def main():
    if not __debug__:
        raise SystemExit('Enable assertions')
    report = json.loads((ROOT/'tail-probe.json').read_text())
    rows, expected = report['rows'], list(schedules())
    assert len(rows) == len(expected) == 93
    for row, spec in zip(rows, expected):
        assert row['left'] == list(range(80))
        for key in ('shared', 'native'):
            assert all(row['right'][j] in (i, None) for i, j in row[key])
        assert tuple(row[k] for k in ('scene', 'case', 'crf', 'right')) == spec
    groups = dict(prior_scenes=rows[:8], new_scenes=rows[8:48], bounce=rows[48:68],
                  targeted=rows[68:], all=rows)
    assert {k: recount(v) for k, v in groups.items()} == report['totals']
    print('First 68 comparisons', recount(rows[:68]))
    print('Targeted comparisons', recount(rows[68:]))
    visibility(rows[69:], json.loads((ROOT/'tail-visibility.json').read_text()))


if __name__ == '__main__':
    main()
