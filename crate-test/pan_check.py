# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare a stationary patch, known panel motion and blind luma motion."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

from triplet_check import annotation, encode, independent, measure, overlap, reverse, series


def cases(group):
    if group == 'late':
        for name, gop, row in series():
            if name == 'late':
                yield gop, row
    elif group in ('pan', 'trace'):
        for _, gop, row in independent():
            if (gop == 23) == (group == 'pan'):
                yield gop, row
    else:
        from test_replays import moving
        # New texture, opposite motion, new shared graphic, edit sign and plane.
        src = moving(756424, 96)[::-1].copy()
        pcm = np.random.default_rng(816520).integers(-9600, 9600, (96, 1600))
        for i, pic in enumerate(src):
            if i % 5 == 1:
                pic[256*144:].reshape(2, 72, 128)[1, 53:58, 63:71] = 45
        assert len(set(map(bytes, src))) == 96
        ids = [i for i in range(96) if not 38 <= i < 44]
        for q in (27, 36):
            for level in (0, 24, 48):
                b = src[ids]
                marks = set(range(4, 90, 9)) if level else set()
                for j in marks:
                    r, c = 27+j % 11, 34+(5*j) % 37
                    patch = b[j, 256*144:].reshape(2, 72, 128)[1, r:r+3, c:c+4]
                    assert patch.min() >= 16+level
                    patch -= level
                name = f'reverse-cr-{level}' if level else 'shared'
                yield 19, (name, q, src, b, ids, pcm, pcm[ids], marks)


def run(tool, mode, raw, pairs):
    stream = bytearray()
    for i, j in sorted(pairs):
        stream.extend(struct.pack('<II', i, j))
        stream.extend(raw[0][i])
        stream.extend(raw[1][j])
    data = subprocess.run([tool, mode], input=stream, stdout=subprocess.PIPE,
                          timeout=30, check=True).stdout
    result = {}
    for line in data.splitlines():
        i, j, lock, dx, dy, score, sign, plane, x, y = map(int, line.split())
        assert (i, j) not in result and lock in (0, 1)
        assert abs(dx) <= 6 and abs(dy) <= 6
        if score:
            assert lock and score >= 360 and abs(sign) == 1 and plane in (0, 1)
            assert 3 <= x <= 122 and 3 <= y <= 66
        else:
            assert sign == plane == x == y == 0
        result[i, j] = lock, dx, dy, score, sign, plane, x, y
    assert result.keys() == {(i, j) for i, j in pairs
                             if (i-1, j-1) in pairs and (i+1, j+1) in pairs}
    return result


def check(tool, mode, raw, pairs):
    result = run(tool, mode, raw, pairs)
    other = run(tool, mode, raw[::-1], reverse(pairs))
    for (i, j), (lock, dx, dy, score, sign, plane, x, y) in result.items():
        assert other[j, i] == (lock, dx, dy, score, -sign, plane, x, y)
    return result


def zone(group, i, rect):
    # Evaluation only. Check the source footprint of the edit or false alarm.
    _, x, y, end_x, end_y = rect
    if group not in ('pan', 'reverse'):
        return 'other'
    if group == 'pan':
        graphic, t = i % 7 == 3 and x < 89 and y < 13 and end_x > 83 and end_y > 9, i
    else:
        graphic, t = i % 5 == 1 and x < 71 and y < 58 and end_x > 63 and end_y > 53, 95-i
    if graphic:
        return 'graphic'
    if any(abs((2*c-3*t+2*r//3) % 221-96) < 11
           for r in range(y, end_y) for c in range(x, end_x)):
        return 'band'
    return 'panel'


def trial(args, gop, row, control):
    from test_replays import decode
    name, q, src, b, ids, audio, sound, marks = row
    with TemporaryDirectory() as folder:
        d = Path(folder)
        paths = [encode(d, 'a', src, audio, 20), encode(d, 'b', b, sound, q, gop=gop)]
        raw = [decode(path) for path in paths]
        assert list(map(len, raw)) == [len(src), len(b)]
        rows, slots = measure(args, paths, raw, d/'ab')
        back, others = measure(args, paths[::-1], raw[::-1], d/'ba')
        assert slots == others
        for field in rows.keys()-{'native'}:
            assert rows[field] == reverse(back[field])
    fixed, extra = rows['rust'], rows['sound']
    assert not fixed & extra
    result = {}
    maps = {'alone': fixed, 'joint': fixed | extra}
    for scope, pairs in maps.items():
        result[scope] = {mode: check(args.tool, mode, raw, pairs)
                         for mode in ('fixed', 'estimate')}
    # The reference map and nominal vector are used only for evaluation.
    full = {(i, j) for j, i in enumerate(ids)}
    assert (fixed | extra) <= full
    ca, cb = Counter(map(bytes, src)), Counter(map(bytes, b))
    gold = {(i, j) for i, j in full if j not in marks and ca[bytes(src[i])] == cb[bytes(b[j])] == 1}
    protected = gold & (rows['primary'] - rows['supported'])
    assert protected <= extra
    edits = annotation(src, b, ids, marks)
    if name == 'shared':
        control = (q, raw[1])
    if marks:
        assert control[0] == q
    erased = {j for j in marks if raw[1][j] == control[1][j]}
    if args.group != 'late':
        assert len(full) == len(gold)+len(marks) == 90
        modes = ['fixed', 'estimate'] + (['panel'] if args.group == 'pan' else [])
        result['known'] = {mode: check(args.tool, mode, raw, full) for mode in modes}
    for mode in ('fixed', 'estimate'):
        for a, z in [('alone', 'joint'), ('joint', 'known')]:
            if z in result:
                assert result[a][mode].items() <= result[z][mode].items()

    def timing(pairs):
        return dict(accepted=len(pairs), correct=len(gold & pairs), missed=len(gold - pairs),
                    wrong=len(pairs - full), modified=sum(j in marks for _, j in pairs & full),
                    ambiguous=sum(j not in marks for _, j in (pairs & full)-gold))

    def count(found, scope):
        expected = {'pan': (-5,-2), 'reverse': (5,2)}.get(args.group)
        overlap_set = found.keys() & scope
        stats = Counter(centers=len(overlap_set), clean=len(overlap_set & gold),
                        protected=len(overlap_set & protected))
        for i, j in overlap_set:
            lock, dx, dy, score, sign, plane, x, y = found[i, j]
            stats['locked'] += lock
            if lock and expected is not None:
                stats['motion_correct'] += (dx, dy) == expected
            if j in marks:
                stats['edits'] += 1
                if j in erased:
                    stats['erased'] += 1
                else:
                    stats['changed'] += 1
                    stats['changed_'+zone(args.group, i, edits[j])] += 1
            if not score:
                continue
            if j in marks:
                stats['flags'] += 1
                if j in erased:
                    stats['erased_flags'] += 1
                elif overlap('native', edits[j], (score, sign, plane, x, y)):
                    stats['localized'] += 1
                    stats['hit_'+zone(args.group, i, edits[j])] += 1
                else:
                    stats['elsewhere'] += 1
            elif (i, j) in gold:
                stats['false'] += 1
                stats['protected_lost'] += (i, j) in protected
                stats['false_'+zone(args.group, i, (plane,x,y,x+3,y+3))] += 1
            else:
                stats['ambiguous_flags'] += 1
        return stats

    views = {}
    for label, scope, pairs in [('alone', 'alone', fixed), ('fixed', 'joint', fixed),
                                ('extra', 'joint', extra), ('known', 'known', full)]:
        if scope in result:
            views[label] = {mode: count(found, pairs) for mode, found in result[scope].items()}
    return dict(group=args.group, case=name, crf=q, eligible=len(gold), edits=len(marks),
                erased=len(erased), protected=len(protected), rust=timing(fixed),
                native=timing(rows['native']), native_reverse=timing(reverse(back['native'])),
                proposed=timing(extra), views=views), control


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff', 'tool'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=('pan', 'trace', 'late', 'reverse'))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    control = None
    for gop, row in cases(args.group):
        data, control = trial(args, gop, row, control)
        print(json.dumps(data, sort_keys=True), flush=True)
