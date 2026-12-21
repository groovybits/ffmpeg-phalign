"""Recount timing-gated warnings from source schedules with standard Python alone."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

from verify_gap_orders import ordered
from verify_gap_trace import expected

HERE = Path(__file__).resolve().parent
RULES = ('measured', 'loose', 'dual', 'center', 'three', 'five', 'separate')


def schedules():
    for scene, name, crf, left, right in expected():
        if name in ('half_rate', 'alternate', 'half_pulse', 'half_run', 'retimed'):
            yield 'prior', scene, name, crf, left, right
    edits = [10, *range(18, 25)]
    for scene, crfs, changes in [
        ('fan', [25, 36], edits), ('pan', [25, 36], edits),
        ('diamond', [25, 36], edits), ('intra', [25], edits),
        ('pan4491', [24], [*range(11, 20), 31]), ('pan7406', [34], [*range(15, 26), 31])
    ]:
        group = 'challenge'
        if scene == 'intra':
            group = 'reset'
        if scene in ('pan4491', 'pan7406'):
            group = 'additional'
        for q in crfs:
            for phase, name in enumerate(('even', 'odd')):
                a = list(range(80))
                path = a[phase::2]
                yield group, scene, name, q, a, path
                yield group, scene, name+'_mix', q, a, [
                    None if k in changes else i for k, i in enumerate(path)]


def verify(row, spec, history):
    group, scene, case, q, a, b = spec
    assert tuple(row[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == spec[1:]
    assert len(a) == len(set(a))
    if group == 'prior':
        old = history[scene, case, q]
        assert all(row[k] == v for k, v in old.items())
    changed = row['changed_bytes']
    if None in b:
        assert len(changed) == len(b) and all(0 <= v <= 256*144*3//2 for v in changed)
    else:
        assert changed is None
    for key, size in [('pairs', 3), ('hints', 12), ('native', 2)]:
        ordered([v[:2] for v in row[key]], a, b)
        assert all(len(v) == size for v in row[key])
    path = sorted(v[:2] for k in ('pairs', 'hints') for v in row[k])
    ordered(path, a, b)

    # Derive millisecond ticks independently of ffprobe.
    def elapsed(i, k, stride):
        def clock(j):
            return int(Fraction(j*1001*stride, 30) + Fraction(1, 2))
        return clock(k) - clock(i)

    candidates = set()
    for (i, j), (x, y) in zip(path, path[1:]):
        if (x-i, y-j) == (2, 1) and abs(elapsed(i, x, 1) - elapsed(j, y, 2)) <= 2:
            candidates.update(((i, j), (x, y)))
    points = sorted(p for p in candidates if 0 < p[0] < len(a)-1)
    # Adjacent observations on a 2:1 diagonal differ by one slow tick.
    assert [v[:2] for v in row['evidence']] == [list(p) for p in points]
    assert all(len(v) == 6 and v[3] >= 0 and v[5] >= 0 for v in row['evidence'])
    flags = {'pairs': [], 'hints': []}
    for key, i, j, rules, _ in warnings(row):
        if 'separate' in rules:
            flags[key].append([i, j])
    assert flags == row['alerts']
    if case == 'retimed':
        assert not points


def vote(phase, support, denominator):
    if abs(phase)*denominator < 1_000_000 or support < 8000:
        return 0
    return 1 if phase > 0 else -1


def warnings(row):
    evidence = {(i, j): values for i, j, *values in row['evidence']}
    signs = {p: vote(v[0], v[1], 64) for p, v in evidence.items()}
    for key in ('pairs', 'hints', 'native'):
        lane = {(i, j) for i, j, *_ in row[key]}
        for i, j in sorted(lane):
            flags = set()
            sign = signs.get((i, j), 0)
            if key != 'native' and (i, j) in evidence:
                flags.add('measured')
                f, s, g, w = evidence[i, j]
                loose = vote(f, s, 80)
                if loose:
                    flags.add('loose')
                    if vote(g, w, 128) == loose:
                        flags.add('dual')
                if sign:
                    flags.add('center')
                    nearby = [(i+2*k, j+k) for k in range(-2, 3)]
                    agree = [signs.get(p) == sign for p in nearby]
                    if any(all(agree[k:k+3]) for k in range(3)):
                        flags.add('three')
                    if all(agree):
                        flags.add('five')
                        if lane.issuperset(nearby):
                            flags.add('separate')
            yield key, i, j, flags, sign


def recount(row, unique):
    a, b = row['left'], row['right']
    c = Counter(trials=1, eligible=sum(x in b for x in a))
    for key, i, j, flags, sign in warnings(row):
        kind = 'modified' if b[j] is None else 'correct' if b[j] == a[i] else 'wrong'
        c[key, kind] += 1
        if kind == 'modified':
            if row['case'].startswith('half_'):
                direction = 1
            else:
                # Earlier panels put the pulse at 10. The later tests use 31.
                later = row['scene'] in ('pan4491', 'pan7406')
                positive_on_even = (j != 31) if later else (j == 10)
                direction = 1 if row['case'].startswith('even') == positive_on_even else -1
            if sign:
                c[key, 'sign error'] += sign != direction
        for flag in flags:
            c[flag, key, kind] += 1
            if flag == 'separate':
                src = 'pan' if row['scene'] == 'intra' else row['scene']
                unique.add((key, src, a[i]))
    return c


def show(group, c, unique):
    print(group, c['trials'], 'trials,', c['eligible'], 'eligible')
    for key in ('pairs', 'hints', 'native'):
        good, modified, wrong = [c[key, t] for t in ('correct', 'modified', 'wrong')]
        print(key, good, 'correct,', modified, 'modified,', wrong, 'wrong time,',
              c['eligible']-good if key != 'hints' else '-', 'missed,',
              sum(k == key for k, *_ in unique), 'distinct separately flagged source positions')
    print('Flags for scored modified / clean, then hinted modified / clean')
    for rule in RULES:
        print(rule, *(c[rule, k, t] for k in ('pairs', 'hints') for t in ('modified', 'correct')))
    print('Wrong signs on modified centers', sum(c[k, 'sign error'] for k in ('pairs', 'hints')))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report', type=Path, nargs='?', default=HERE/'neighbor-phase.json')
    args = p.parse_args()
    if not __debug__:
        p.error('Enable assertions')
    history = {(r['scene'], r['case'], r['crf']): r
               for r in json.loads((HERE/'gap-trace.json').read_text())}
    data = json.loads(args.report.read_text())
    assert len(data) == 60
    counts, distinct = {}, {}
    for row, spec in zip(data, schedules(), strict=True):
        verify(row, spec, history)
        for label in (spec[0], 'all'):
            unique = distinct.setdefault(label, set())
            counts.setdefault(label, Counter()).update(recount(row, unique))
        if row['scene'] in ('pan', 'intra') and row['case'].endswith('_mix') and row['crf'] == 25:
            print(row['scene'], row['case'], 'changed bytes at 25,26', row['changed_bytes'][25:27],
                  'phase and support', [v[2:4] for v in row['evidence'] if v[1] in (25, 26)])
    for label in ('prior', 'challenge', 'reset', 'additional', 'all'):
        show(label, counts[label], distinct[label])


if __name__ == '__main__':
    main()
