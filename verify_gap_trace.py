"""Recreate source identities without video, FFmpeg, NumPy or the matching code."""
import argparse
from collections import Counter
import json
from pathlib import Path

from verify_gap_orders import ordered
from verify_patch_motion import schedules

HERE = Path(__file__).resolve().parent
KINDS = ('correct', 'modified', 'wrong_tick', 'repeat')
HALF = ('half_rate', 'alternate', 'off_grid', 'off_grid_late')


def expected():
    yield from schedules()
    ids = list(range(0, 144, 2))
    cases = dict(intact=ids, other_ticks=list(range(1, 144, 2)),
                 trim_drop=ids[7:31]+ids[34:], hold=ids[:31]+[60]*3+ids[31:],
                 pulse=ids[:29]+[None]+ids[30:], run=ids[:22]+[None]*20+ids[42:],
                 half_rate=ids[::2])
    for case, path in cases.items():
        for q in (26, 37):
            yield 'pendulum', case, q, ids, path
    prefix = list(range(144, 256))
    for q in (26, 37):
        for case, path in [('insert', prefix+ids), ('replay', ids+prefix+ids),
                           ('unrelated', prefix)]:
            yield 'cuts', case, q, ids, path
    for scene in ('pendulum', 'panels'):
        for q in (26, 37):
            if scene == 'panels':
                yield scene, 'half_rate', q, ids, ids[::2]
            yield scene, 'alternate', q, ids, ids[1::2]
            yield scene, 'off_grid', q, ids, list(range(1, 144, 4))
            yield scene, 'off_grid_late', q, ids, list(range(3, 144, 4))
            yield scene, 'retimed', q, ids, ids
    for q in (26, 37):
        path = list(range(108))
        yield 'cuts', 'swap', q, path, path[36:72]+path[:36]+path[72:]
    for scene in ('pendulum', 'panels'):
        for q in (26, 37):
            path = ids[::2]
            yield scene, 'half_pulse', q, ids, path[:16]+[None]+path[17:]
            yield scene, 'half_run', q, ids, path[:12]+[None]*10+path[22:]
    path = list(range(0, 128, 2))
    for q in (28, 39):
        yield 'needle', 'half_rate', q, path, path[::2]
        yield 'needle', 'alternate', q, path, path[1::2]
        yield 'needle', 'off_grid', q, path, list(range(1, 128, 4))
        yield 'needle', 'off_grid_late', q, path, list(range(3, 128, 4))


def verify(row, spec, distinct):
    assert tuple(row[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == spec
    scene, case, _, a, b = spec
    unique = {x for x in a if x is not None and a.count(x) == b.count(x) == 1}
    count = Counter(trials=1, eligible=len(unique))
    combined = sorted([v[:2] for key in ('pairs', 'hints') for v in row[key]])
    ordered(combined, a, b)
    p = row['pairs']
    for key, size in [('pairs', 3), ('native', 2), ('hints', 12)]:
        ordered([v[:2] for v in row[key]], a, b)
        for v in row[key]:
            assert len(v) == size and all(type(x) is int and x >= 0 for x in v)
            i, j = v[:2]
            if b[j] is None:
                kind = 'modified'
            elif a[i] != b[j]:
                kind = 'wrong_tick'
            else:
                kind = 'correct' if a[i] in unique else 'repeat'
            count[key, kind] += 1
            if key == 'hints':
                _, _, bits, tier, peer, scope, u, w, run, _, center, ring = v
                assert bits <= 8 and 1 <= tier <= 4 and peer in (0, 1)
                assert scope == (0 if not p else 1 if i < p[0][0] else 2 if i > p[-1][0] else 3)
                assert center <= 192*255 and ring <= 8*192*255
                assert (u == w == run == 0) or (1 <= u <= 12 and 1 <= w <= 12 and run)
                if run and case in (*HALF, 'half_run', 'half_pulse'):
                    assert u == 2*w
                count[tier, kind] += 1
                count['scope', scope] += 1
                if kind == 'correct':
                    # The insert uses the pendulum sequence too.
                    source = 'pendulum' if scene == 'cuts' and case == 'insert' else scene
                    distinct.add((source, a[i]))
    return count


def show(label, c):
    print(label, c['trials'], 'trials,', c['eligible'], 'unique pairs across trials')
    for key in ['pairs', 'native', 'hints', 1, 2, 3, 4]:
        vals = [c[key, k] for k in KINDS]
        print(key, *vals, 'missed '+str(c['eligible']-vals[0]) if key in ('pairs', 'native') else '')


def regions(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    tests = [s for s in expected() if s[0] != 'cuts' and s[1] != 'retimed'
             and len(s[3]) == len(s[4]) and all(y in (None, x) for x, y in zip(*s[3:]))]
    assert len(tests) == 28
    count = Counter()
    for (scene, case, q, band), spec in zip(rows, tests, strict=True):
        assert (scene, case, q) == spec[:3]
        for k, (i, correct, low, high) in zip(range(18, 43), band, strict=True):
            assert i == k and correct == int(spec[3][k] == spec[4][k])
            for width, fields in ((32, low), (128, high)):
                assert len(fields) == 8 and 0 <= fields[0] < (16 if width == 32 else 144)
                assert fields[1] >= 192 and set(fields[2:5]) <= set(range(5))
                for measure, vote in zip(('tile', 'area', 'whole'), fields[2:5]):
                    count[width, measure, correct] += vote >= 3
            if scene == 'needle' and case in ('intact', 'pulse5') and q == 28 and i == 22:
                print(scene, case, 'phase, center and ring', high[5:])
    for width in (32, 128):
        for measure in ('tile', 'area', 'whole'):
            print(width, measure, 'vote >= 3, clean / modified', count[width, measure, 1],
                  count[width, measure, 0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path, nargs='?', default=HERE/'gap-trace.json')
    parser.add_argument('regions', type=Path, nargs='?', default=HERE/'neighborhood.jsonl')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    rows = json.loads(args.report.read_text())
    assert len(rows) == 86
    previous = json.loads((HERE/'patch-motion.json').read_text())
    assert len(previous) == 30
    for old, row in zip(previous, rows[:30], strict=True):
        assert old['guarded'] == [v[:2] for v in row['pairs']] and old['native'] == row['native']
    groups, distinct = {}, set()
    for row, spec in zip(rows, expected(), strict=True):
        c = verify(row, spec, distinct)
        case = row['case']
        labels = ['total', row['scene']]
        if case in HALF:
            labels.append('disjoint' if case.startswith('off_grid') else 'sampled')
            if spec[0] == 'needle':
                labels.append('needle '+labels[-1])
        if case in ('half_run', 'half_pulse'):
            labels.append('mixed at half rate')
        if case in ('insert', 'swap', 'retimed', 'replay', 'unrelated'):
            labels.append(case)
        for label in labels:
            groups.setdefault(label, Counter()).update(c)
    print('Columns', *KINDS)
    for label, c in groups.items():
        show(label, c)
    for label, included in [('sampling', HALF), ('mixed', ('half_run', 'half_pulse'))]:
        hits = {(r['scene'], r['left'][i]) for r in rows if r['case'] in included
                for i, j, *_ in r['hints'] if r['left'][i] == r['right'][j]}
        print(label, 'distinct source positions correctly hinted', len(hits))
    print('Distinct correctly hinted source positions across encodes and edits', len(distinct))
    regions(args.regions)


if __name__ == '__main__':
    main()
