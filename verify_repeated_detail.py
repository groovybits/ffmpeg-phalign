"""Recount generated proposals independently of matching and quality scoring."""
from collections import Counter
import json
from pathlib import Path

from test_repeated_detail import recount

HERE = Path(__file__).resolve().parent


def summarize(rows):
    totals = Counter()
    for row in rows:
        left, right = row['left'], row['right']
        truth = {(i, right.index(v)) for i, v in enumerate(left)
                 if left.count(v) == right.count(v) == 1}
        totals['eligible'] += len(truth)
        for method in ('shared', 'native'):
            pairs = {tuple(p) for p in row[method]}
            assert len(pairs) == len(row[method])
            totals[method, 'correct'] += len(pairs & truth)
            totals[method, 'extra'] += len(pairs - truth)
        for i, j, rank in row['proposals']:
            kind = ('correct' if (i, j) in truth else 'blend' if right[j] is None
                    else 'copy' if left[i] == right[j] else 'off')
            for stage in range(1, rank+1):
                totals[stage, kind] += 1
    return totals


def scores(c, stage):
    return [c[stage, k] for k in ('correct', 'blend', 'off', 'copy')]


def main():
    if not __debug__:
        raise RuntimeError('Enable assertions')
    rows = json.loads((HERE/'repeated-detail.json').read_text())
    recount(rows)
    totals = summarize(rows)
    assert len(rows) == 54 and totals['eligible'] == 1917
    assert all(not r[k] for r in rows for k in ('shared', 'native'))
    assert [scores(totals, s) for s in range(1, 6)] == [
        [1699, 713, 187, 1], [864, 106, 0, 0], [851, 106, 0, 0],
        [636, 29, 0, 0], [518, 12, 0, 0]]
    for q in (0, 24, 38):
        c = summarize([r for r in rows if r['crf'] == q])
        print(q, c['eligible'], [scores(c, s) for s in range(1, 6)])
        if q:
            assert not sum(scores(c, 5))
    for scene, correct, wrong in [('disk', 190, 0), ('diamond', 190, 0), ('slow', 138, 12)]:
        c = summarize([r for r in rows if r['case'].startswith(scene)])
        assert scores(c, 5) == [correct, wrong, 0, 0]
    demo = json.loads((HERE/'blend-metrics.json').read_text())
    assert demo['shared'] == [[i, 2*i] for i in range(48)]
    assert demo['native'] == demo['possible_mixtures'] == []
    assert demo['source_pts_ms'][:48] == demo['delivery_pts_ms'][::2]
    for name, r in demo['metrics'].items():
        assert r['original']['frames'] == r['midpoint']['frames'] == 48
        assert r['full']['frames'] == 96
        print(name, r['midpoint'])


if __name__ == '__main__':
    main()
