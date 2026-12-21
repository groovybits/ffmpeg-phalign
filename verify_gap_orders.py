"""Rebuild source identity schedules and count proposals without running either matcher."""
import argparse
from collections import Counter
from itertools import chain, pairwise
import json
from pathlib import Path

from verify_chroma_guard import fresh_schedule
from verify_chroma_motion import schedules

HERE = Path(__file__).resolve().parent


def edits():
    even = list(range(0, 128, 2))
    spans = {
        'intact': even,
        'opposite': even[:19] + list(range(39, 55, 2)) + even[27:],
        'hold_skip': even[:19] + even[20:27] + even[26:],
        'copy': even[:19] + even[6:14] + even[27:],
        'blend5': even[:19] + [None]*8 + even[27:],
        'blend25': even[:19] + [None]*8 + even[27:],
        'pulse5': even[:22] + [None] + even[23:],
    }
    for scene in ('shuttle', 'orbit_insert'):
        for case, ids in spans.items():
            for q in (28, 39):
                yield scene, case, q, even, ids


def ordered(pairs, a, b):
    assert all(0 <= i < len(a) and 0 <= j < len(b) for i, j in pairs)
    assert all(i < u and j < v for (i, j), (u, v) in pairwise(pairs))


def recount(row):
    a, b = row['left'], row['right']
    unique = {i for i in a if i is not None and a.count(i) == b.count(i) == 1}
    counts = Counter(trials=1, eligible=len(unique))

    def kind(i, j):
        if a[i] is None or a[i] != b[j]:
            return 'wrong'
        return 'correct' if a[i] in unique else 'copy'

    for key in ('guarded', 'native'):
        ordered(row[key], a, b)
        for i, j in row[key]:
            counts[key, kind(i, j)] += 1
    baseline = row['guarded']
    scores = {(i, j): z for i, j, z in row['votes']}
    assert len(scores) == len(row['votes'])
    windows = {}
    for start, stop in pairwise(baseline):
        i, j = start
        u, v = stop
        if u-i != v-j or not 1 < u-i <= 17:
            continue
        counts['windows'] += 1
        clean = kind(i, j) == kind(u, v) == 'correct'
        ranks = []
        for k in range(1, u-i):
            windows[i+k, j+k] = clean
            ranks.append(scores.get((i+k, j+k), 0))
        assert (min(ranks) >= 4) == (max(ranks) == 5)
        if max(ranks) == 5:
            assert min(ranks) == 5
    counts['examined'] = int(bool(windows))
    assert scores.keys() <= windows.keys()
    ordered(sorted([tuple(p) for p in baseline]+list(scores)), a, b)
    for (i, j), rank in scores.items():
        assert 1 <= rank <= 5
        for stage in range(1, rank+1):
            counts[stage, kind(i, j)] += 1
            if windows[i, j]:
                counts['clean', stage, kind(i, j)] += 1
    return counts


def display(label, rows):
    c = Counter()
    for r in rows:
        c.update(recount(r))
    print(label, len(rows), 'cases,', c['examined'], 'with gaps,',
          c['windows'], 'intervals,', c['eligible'], 'eligible')
    for key in ('native', 'guarded', 1, 2, 3, 4, 5):
        score = [c[key, t] for t in ('correct', 'wrong', 'copy')]
        if isinstance(key, int):
            clean = [c['clean', key, t] for t in ('correct', 'wrong', 'copy')]
            print('stage', key, 'additional', *score, 'between unique correct endpoints', *clean)
        else:
            print(key, *score, 'missed', c['eligible']-score[0], 'emitted', sum(score))


def visibility(path, fresh):
    checks = json.loads(path.read_text())
    assert len(checks) == 12
    labels = {(r['scene'], r['case'], r['crf']): r for r in fresh}
    expected = {(s, c, q) for s in ('shuttle', 'orbit_insert')
                for c in ('pulse5', 'blend5') for q in (0, 28, 39)}
    for row in checks:
        key = row['scene'], row['case'], row['crf']
        expected.remove(key)
        scene, case, level = key
        assert set(row['input']) == ({'22'} if case == 'pulse5' else set(map(str, range(19, 27))))
        assert 0 <= row['identical_packets'] <= 64
        assert (len(set(row['annex_b_sha256'])) == 1) == row['same_stream']
        assert (len(set(row['yuv_sha256'])) == 1) == (not row['decoded'])
        if level == 0:
            assert row['decoded'] == row['input'] and not row['same_stream']
        if row['same_stream']:
            assert len(set(row['stream_sizes'])) == 1 and not row['decoded'] and not row['thumbnail']
            orig, edited = labels[scene, 'intact', level], labels[key]
            assert all(orig[k] == edited[k] for k in ('guarded', 'native', 'votes'))
            print('Equal elementary streams', key, row['stream_sizes'][0], 'bytes,',
                  row['identical_packets'], 'equal packet records')
    assert not expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', nargs='?', type=Path, default=HERE/'gap-orders.json')
    parser.add_argument('--visibility', type=Path, default=HERE/'gap-visibility.json')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    data = json.loads(args.path.read_text())
    old = json.loads((HERE/'chroma-guard.json').read_text())['rows']
    assert len(old) == len(data['prior']) == 198 and len(data['fresh']) == 28
    for r, v in zip(old, data['prior'], strict=True):
        r['votes'] = v
    rows = old + data['fresh']
    for r, schedule in zip(rows, chain(schedules(), fresh_schedule(), edits()), strict=True):
        assert tuple(r[k] for k in ('scene', 'case', 'crf', 'left', 'right')) == schedule
    print('Counts in order of correct, wrong, ambiguous copies')
    display('prior', old)
    display('shuttle', data['fresh'][:14])
    display('orbit_insert', data['fresh'][14:])
    display('combined', rows)
    visibility(args.visibility, data['fresh'])


if __name__ == '__main__':
    main()
