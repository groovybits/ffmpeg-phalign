"""Independently check source IDs, candidates and conflict flags using the saved maps."""
from collections import Counter
import json
from pathlib import Path
from verify_regions import schedule

HERE = Path(__file__).resolve().parent
BITS = {1: 'global', 2: 'luma', 4: 'cb', 8: 'cr', 16: 'distinct', 32: 'center',
        64: 'conflict', 128: 'persistent'}


def schedules():
    yield from schedule()
    for scene in ('color_clock', 'orbit'):
        for name, case, q, left, right in schedule():
            if name == 'strip':
                yield scene, case, q, left, right
        for q in (28, 39):
            yield scene, 'twins', q, list(range(128)), list(range(128))
            if scene == 'orbit':
                yield scene, 'other_program', q, list(range(0, 128, 2)), list(range(128, 192))

    for scene in ('only_cb', 'only_cr'):
        for q in (28, 39):
            yield scene, 'twins', q, list(range(128)), list(range(128))
            yield scene, 'odd', q, list(range(0, 128, 2)), list(range(1, 128, 2))

    for scene in ('color_clock', 'orbit'):
        for case in ('all', 'pulse'):
            ids = [None if case == 'all' or 32 <= i <= 38 or i == 72 else i for i in range(128)]
            for weight in (5, 15, 25):
                for q in (28, 39):
                    yield scene, f'{case}_{weight}', q, list(range(128)), ids


def groups(row):
    base = [tuple(p) for p in row['shared']]
    flags = {(i, j): v for i, j, v in row['votes']}
    assert len(flags) == len(row['votes'])
    for (i, j), value in flags.items():
        assert 0 < value < 256
        if value >= 64:
            assert value in (64, 192) and (i, j) in base
            assert 0 < i < len(row['left'])-1 and 0 < j < len(row['right'])-1
        else:
            assert abs(i-j) <= 96
            assert all((i-x)*(j-y) > 0 for x, y in base)
            assert not value & 32 or value & 16
        if value & 128:
            assert flags.get((i-1, j-1), 0) & 64 and flags.get((i+1, j+1), 0) & 64
    maps = {name: sorted(k for k, value in flags.items() if value & bit)
            for bit, name in BITS.items()}
    centered = maps['center']
    maps['three'] = [(i, j) for u, (i, j), v in zip(centered, centered[1:], centered[2:])
                     if u == (i-1, j-1) and v == (i+1, j+1)]
    maps['shared'], maps['native'] = base, row['native']
    for key in ('shared', 'native'):
        assert all(x < i and y < j for (x, y), (i, j) in zip(maps[key], maps[key][1:]))
    return maps


def recount(rows):
    out = Counter()
    for r in rows:
        a, b = r['left'], r['right']
        unique = {v for v in a if a.count(v) == b.count(v) == 1}
        out.update(trials=1, eligible=len(unique))
        for name, pairs in groups(r).items():
            assert len({i for i, _ in pairs}) == len({j for _, j in pairs}) == len(pairs)
            assert all(0 <= i < len(a) and 0 <= j < len(b) for i, j in pairs)
            correct = sum(a[i] == b[j] and a[i] in unique for i, j in pairs)
            wrong = sum(a[i] != b[j] for i, j in pairs)
            out[name+'_correct'] += correct
            out[name+'_wrong'] += wrong
            out[name+'_repeat'] += len(pairs)-correct-wrong
            if name in ('native', 'shared'):
                out[name+'_missed'] += len(unique)-correct
    return dict(out)


def main():
    if not __debug__:
        raise SystemExit('Enable assertions')
    prior = json.loads((HERE/'region-fusion.json').read_text())['rows']
    data = json.loads((HERE/'chroma-motion.json').read_text())
    rows = data['rows']
    assert len(rows) == 168 and len(prior) == 118
    for r, item in zip(rows, schedules(), strict=True):
        assert tuple(r[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == item
    for old, row in zip(prior, rows[:118], strict=True):
        assert row['shared'] == old['shared']
        for new_bit, old_bit in [(1, 16384), (2, 262144)]:
            assert [(i, j) for i, j, m in row['votes'] if m & new_bit] == [
                (i, j) for i, j, m in old['votes'] if m & old_bit]
    for group, subset in [('previous', rows[:102]), ('strip', rows[102:118]),
                          ('orbit', rows[118:136]), ('single', rows[136:144]),
                          ('challenges', rows[144:])]:
        result = recount(subset)
        assert data['totals'][group] == result
        print(group, len(subset), result['eligible'], 'eligible. Correct / wrong / repeat')
        for name in ('shared', 'native', *BITS.values(), 'three'):
            print(name, *(result[name+'_'+k] for k in ('correct', 'wrong', 'repeat')))


if __name__ == '__main__':
    main()
