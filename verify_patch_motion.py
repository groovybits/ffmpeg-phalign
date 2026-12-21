"""Reconstruct schedules and compare proposed and forced pairs without video files."""
import argparse
from collections import Counter
import json
from pathlib import Path

from verify_gap_orders import edits, recount

HERE = Path(__file__).resolve().parent
RULES = ('order', 'signal', 'phase40', 'phase80', 'tangent', 'both')


def schedules():
    for item in edits():
        if item[0] == 'shuttle':
            yield item
    for case, changed in [('control', []), ('pulse', [26]), ('run', range(18, 34))]:
        ids = list(range(56))
        for q in (0, 28):
            yield 'slow', case, q, ids, [None if i in changed else i for i in ids]
    ids = list(range(0, 128, 2))
    for case in ('intact', 'opposite', 'pulse5', 'blend5', 'blend25'):
        altered = ids.copy()
        if case == 'opposite':
            altered[19:27] = range(39, 55, 2)
        elif case == 'pulse5':
            altered[22] = None
        elif case.startswith('blend'):
            altered[19:27] = [None]*8
        for q in (28, 39):
            yield 'needle', case, q, ids, altered


def verify(row, expected):
    assert tuple(row[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == expected
    a, b = row['left'], row['right']
    actual = {(i, j) for i, j, z in row['votes'] if z >= 2}
    fixed = {(i, i) for i in range(18, 28)}
    assert [(i, j) for i, j, *_ in row['evidence']] == sorted(actual | fixed)
    assert len(row['changed']) == 3
    for indices in row['changed']:
        assert indices == sorted(set(indices)) and set(indices) <= set(range(len(b)))
    if a == b:
        assert not any(row['changed'])
    if not row['crf']:
        assert row['changed'][0] == [j for j, v in enumerate(b) if v is None]
    c = recount(row)
    for i, j, low, high in row['evidence']:
        kind = 'wrong' if a[i] != b[j] else 'copy' if b.count(a[i]) > 1 else 'correct'
        for width, values in ((32, low), (128, high)):
            assert len(values) == 14 and values[1] >= 192
            assert 0 <= values[0] < (16 if width == 32 else 144)
            for offset, area in [(2, 'frame'), (8, 'patch')]:
                rules = values[offset:offset+6]
                assert set(rules) <= {0, 1}
                order, signal, loose, tight, tangent, both = rules
                assert order >= signal >= loose >= tight and tangent <= signal
                assert both == tangent * loose
                for group, points in [('gap', actual), ('band', fixed)]:
                    if (i, j) not in points:
                        continue
                    for name, bit in zip(('tested', *RULES), (1, *rules)):
                        c[group, width, area, name, kind] += bit
    return c


def show(label, c):
    print(label, c['trials'], 'comparisons', c['eligible'], 'eligible')
    for k in ('guarded', 'native', 2, 4, 5):
        print(k, [c[k, kind] for kind in ('correct', 'wrong', 'copy')])
    print('Each column shows correct / wrong / copies')
    print('set, width, region, tested,', ', '.join(RULES))
    for group in ('gap', 'band'):
        for w in (32, 128):
            for area in ('frame', 'patch'):
                print(group, w, area, *('/'.join(str(c[group, w, area, key, kind])
                                                 for kind in ('correct', 'wrong', 'copy'))
                                        for key in ('tested', *RULES)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', nargs='?', type=Path, default=HERE/'patch-motion.json')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    data = json.loads(args.report.read_text())
    prior = json.loads((HERE/'gap-orders.json').read_text())['fresh']
    by_scene = {name: Counter() for name in ('shuttle', 'slow', 'needle')}
    for k, (row, spec) in enumerate(zip(data, schedules(), strict=True)):
        if row['scene'] == 'shuttle':
            assert all(row[key] == value for key, value in prior[k].items())
        by_scene[row['scene']].update(verify(row, spec))
    # Multiple encodes may revisit the very same source picture.
    keys = Counter()
    for row in data:
        gaps = {(i, j) for i, j, z in row['votes'] if z >= 2}
        for i, j, _, high in row['evidence']:
            if (i, j) in gaps and high[-1]:
                keys[row['scene'], i, j] += 1
    print('Fine patch, combined, grouped by scene and index pair', sorted(keys.items()))
    total = Counter()
    for name, counts in by_scene.items():
        show(name, counts)
        total.update(counts)
    assert total['trials'] == 30
    show('all', total)


if __name__ == '__main__':
    main()
