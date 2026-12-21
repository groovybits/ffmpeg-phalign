"""Recount regional fusion results without a compiler or third-party packages."""
from collections import Counter
import json
from pathlib import Path
from verify_regions import schedule

HERE = Path(__file__).resolve().parent
BITS = {
    'whole64': 1, 'whole256': 2, 'halves': 4, 'quarters': 8, 'broadcast': 16,
    'motion': 32, 'cascade': 64, 'phase': 128, 'anchored': 256,
    'sum_quarters': 512, 'sum_broadcast': 1024, 'sum_motion': 2048,
    'small_motion': 4096, 'global_y': 8192, 'global_yuv': 16384,
    'local_y': 32768, 'local_yuv': 65536, 'joint_y': 131072, 'joint_yuv': 262144,
    'sum_halves': 524288,
}
for name in ('motion', 'halves', 'quarters', 'broadcast', 'anchored'):
    BITS['agree_'+name] = 2 | BITS[name]
for name in ('sum_motion', 'anchored'):
    for mode in ('joint_y', 'joint_yuv'):
        BITS[name+'_'+mode] = BITS[name] | BITS[mode]


def check(rows):
    counts = Counter()
    for row in rows:
        a, b = row['left'], row['right']
        eligible = {x for x in a if a.count(x) == b.count(x) == 1}
        counts.update(trials=1, eligible=len(eligible))
        proposals = {'shared': row['shared']}
        votes = {(i, j): m for i, j, m in row['votes']}
        assert len(votes) == len(row['votes'])
        for (i, j), bits in votes.items():
            assert 0 < bits < 2**20 and abs(i-j) <= 96
            assert all((i-x)*(j-y) > 0 for x, y in row['shared'])
        for mode, required in BITS.items():
            proposals[mode] = [p for p, m in votes.items() if m & required == required]
        for mode in ('global_y', 'global_yuv', 'local_yuv', 'joint_yuv'):
            ordered = sorted(proposals[mode])
            proposals[mode+'_run'] = [(i, j) for u, (i, j), v in
                                      zip(ordered, ordered[1:], ordered[2:])
                                      if u == (i-1, j-1) and v == (i+1, j+1)]
        for mode, points in proposals.items():
            assert len({i for i, j in points}) == len({j for i, j in points}) == len(points)
            assert all(0 <= i < len(a) and 0 <= j < len(b) for i, j in points)
            good = sum(a[i] == b[j] and a[i] in eligible for i, j in points)
            wrong = sum(a[i] != b[j] for i, j in points)
            counts[mode+'_correct'] += good
            counts[mode+'_wrong'] += wrong
            counts[mode+'_repeat'] += len(points)-good-wrong
            if mode == 'shared':
                counts['missed'] += len(eligible)-good
    return dict(counts)


def main():
    if not __debug__:
        raise SystemExit('Enable assertions')
    before = json.loads((HERE/'regions.json').read_text())['rows']
    report = json.loads((HERE/'region-fusion.json').read_text())
    rows = report['rows']
    assert len(before) == 102 and len(rows) == 118
    for old, r in zip(before, rows[:102], strict=True):
        assert all(old[k] == r[k] for k in old if k != 'votes')
        assert old['votes'] == [[i, j, m & 511] for i, j, m in r['votes'] if m & 511]
    color = [('color_clock', case, q, a, b) for s, case, q, a, b in schedule() if s == 'strip']
    color += [('color_clock', 'twins', q, list(range(128)), list(range(128))) for q in (28, 39)]
    for r, expected in zip(rows, list(schedule())+color, strict=True):
        assert tuple(r[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == expected
    for k, group in [('previous', rows[:102]), ('color', rows[102:])]:
        totals = check(group)
        assert totals == report['totals'][k]
        print(k, totals['eligible'], 'eligible,', totals['missed'], 'missed')
        for method in (*BITS, 'global_y_run', 'global_yuv_run', 'local_yuv_run', 'joint_yuv_run'):
            print(method, *(totals[method+'_'+v] for v in ('correct', 'wrong', 'repeat')))


if __name__ == '__main__':
    main()
