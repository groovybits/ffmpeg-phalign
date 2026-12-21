# SPDX-License-Identifier: LGPL-2.1-or-later
"""Review motion flags using the other chroma plane. Never alter a pair map."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from pan_check import cases, check, encode, measure, overlap, reverse

RULES = ('motion', 'quiet', 'both', 'either')
SCENES = {'east': (418291, 4, -3, 17), 'south': (823714, -3, 5, 25)}
MODES = ('shared', 'single', 'opposite', 'together', 'bright')


def decide(other, cb, cr, luma):
    # Absolute error sums over 9 other-plane samples and 36 luma samples.
    # cb and cr are signed sums. Require a coherent shift on each plane.
    quiet = other <= 6*9
    weaker = min(abs(cb), abs(cr))
    both = weaker >= 10*9 and 2*weaker >= luma
    return True, quiet, both, quiet or both


def assess(a, b, plane, x, y):
    def region(frame, offset, stride, col, row, size):
        return np.frombuffer(frame, np.uint8, stride*size, offset+stride*row).reshape(
            size, stride)[:, col:col+size].astype(np.int16)

    def difference(*args):
        return region(b, *args)-region(a, *args)
    uv = [difference(256*144+p*128*72, 128, x, y, 3) for p in range(2)]
    lum = difference(0, 256, 2*x, 2*y, 6)
    values = (int(abs(uv[1-plane]).sum()), int(uv[0].sum()), int(uv[1].sum()), int(abs(lum).sum()))
    return decide(*values)


def self_test():
    assert decide(54, 54, 180, 50) == (True, True, False, True)
    assert decide(55, 55, 180, 50) == (True, False, False, False)
    assert decide(90, 90, -90, 180) == (True, False, True, True)
    assert decide(90, 90, -90, 181) == (True, False, False, False)
    assert decide(89, 89, 180, 0) == (True, False, False, False)
    for plane in (0, 1):
        a = np.full(256*216, 128, dtype=np.uint8)
        b = a.copy()
        uv = b[256*144:].reshape(2, 72, 128)
        uv[plane, 66:69, 122:125] -= 28
        uv[1-plane, 66:69, 122:125] += 12
        for luma in (6, 7):
            b[:256*144].reshape(144, 256)[132:138, 244:250] = 128+luma
            for x, y in ((a, b), (b, a)):
                assert assess(bytes(x), bytes(y), plane, 122, 66) == (True, False, luma == 6, luma == 6)


def fresh(scene):
    seed, dx, dy, gop = SCENES[scene]
    rng = np.random.default_rng(seed)
    y, x = np.indices((144, 256))
    background = rng.integers(32, 192, (18, 32))
    source = []
    for t in range(96):
        patch = background[(y-dy*t)//8 % 18, (x-dx*t)//8 % 32]
        band = abs((x+4*t-y//5) % 193-90) < 10
        lum = np.where(band, 208, patch+(x+y+2*t) % 11)
        cb = np.where(band, 79, 122+patch//8)[::2, ::2]
        cr = np.where(band, 186, 136-patch//6)[::2, ::2]
        if t % 6 == 2:
            cb[9:14, 79:86], cr[9:14, 79:86] = 206, 61
        source.append(np.concatenate([m.ravel() for m in (lum, cb, cr)]))
    src = np.array(source, dtype=np.uint8)
    assert len(set(map(bytes, src))) == len(src)
    audio = rng.integers(-10000, 10000, (96, 1600))
    ids = [i for i in range(96) if not 39 <= i < 45]
    for q in (26, 37):
        for mode in MODES:
            b = src[ids]
            marks = set() if mode == 'shared' else set(range(5, 90, 9))
            for n, j in enumerate(sorted(marks)):
                h, w = 17+(3*j) % 37, 16+(7*j) % 84
                level = (24, 48)[n % 2]
                cb, cr = b[j, 256*144:].reshape(2, 72, 128)[:, h:h+3, w:w+4]
                cb += level
                if mode != 'single':
                    if mode == 'together':
                        cr += level
                    else:
                        cr -= level
                if mode == 'bright':
                    b[j, :256*144].reshape(144, 256)[2*h:2*h+6, 2*w:2*w+8] += 20
            assert b.min() >= 16 and b.max() <= 240
            yield gop, (mode, q, src, b, ids, audio, audio[ids], marks)


def rectangles(src, b, ids, marks):
    out = {}
    for j, i in enumerate(ids):
        delta = src[i] != b[j]
        assert bool(delta.any()) == (j in marks)
        if j in marks:
            out[j] = []
            for p, mask in enumerate(delta[256*144:].reshape(2, 72, 128)):
                y, x = np.nonzero(mask)
                if len(y):
                    assert len(y) == (y.max()-y.min()+1)*(x.max()-x.min()+1)
                    out[j].append((p, x.min(), y.min(), x.max()+1, y.max()+1))
            assert out[j]
    return out


def review(tool, raw, pairs):
    found = check(tool, 'estimate', raw, pairs)
    results = {}
    for (i, j), (lock, dx, dy, score, sign, plane, x, y) in found.items():
        votes = (False,)*len(RULES)
        if score:
            a, b = raw[0][i], raw[1][j]
            votes = assess(a, b, plane, x, y)
            assert votes == assess(b, a, plane, x, y)
        results[i, j] = (score, sign, plane, x, y), votes, lock
    return results


def trial(args, gop, row, baseline):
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
        for key in rows.keys()-{'native'}:
            assert rows[key] == reverse(back[key])
    fixed, extra = rows['rust'], rows['sound']
    assert not fixed & extra
    alone = review(args.tool, raw, fixed)
    joint = review(args.tool, raw, fixed | extra) if extra else alone
    assert alone.items() <= joint.items()

    # Ground truth and clean delivery enter only the evaluation below.
    full = {(i, j) for j, i in enumerate(ids)}
    assert fixed | extra <= full
    ca, cb = Counter(map(bytes, src)), Counter(map(bytes, b))
    gold = {(i, j) for i, j in full if j not in marks and ca[bytes(src[i])] == cb[bytes(b[j])] == 1}
    protected = gold & (rows['primary']-rows['supported'])
    assert protected <= extra
    rect = rectangles(src, b, ids, marks)
    if name == 'shared':
        baseline = q, raw[1]
    if marks:
        assert baseline[0] == q
    equal = {j for j in marks if raw[1][j] == baseline[1][j]}

    def timing(pairs):
        modified = sum(j in marks for i, j in pairs & full)
        return dict(accepted=len(pairs), correct=len(pairs & gold), wrong=len(pairs-full),
                    modified=modified, ambiguous=len((pairs & full)-gold)-modified)

    def counts(found, pairs):
        scope = found.keys() & pairs
        stats = Counter(centers=len(scope), clean=len(scope & gold), protected=len(scope & protected))
        rules = {k: Counter() for k in RULES}
        for i, j in scope:
            witness, votes, lock = found[i, j]
            stats['locked'] += lock
            if j in marks:
                stats['equal' if j in equal else 'changed'] += 1
            for key, flag in zip(RULES, votes, strict=True):
                if flag:
                    c = rules[key]
                    if j in equal:
                        c['equal_flags'] += 1
                    elif j in marks:
                        hit = any(overlap('native', box, witness) for box in rect[j])
                        c['localized' if hit else 'elsewhere'] += 1
                    elif (i, j) in gold:
                        c['lost'] += 1
                        c['protected_lost'] += (i, j) in protected
                    else:
                        c['ambiguous_flags'] += 1
        return dict(stats=stats, **rules)

    views = dict(alone=counts(alone, fixed), fixed=counts(joint, fixed), extra=counts(joint, extra))
    if args.scene != 'late':
        assert len(gold)+len(marks) == len(full) == 90
        known = joint if fixed | extra == full else review(args.tool, raw, full)
        assert joint.items() <= known.items()
        views['known'] = counts(known, full)
    return dict(scene=args.scene, case=name, crf=q, eligible=len(gold), edits=len(marks),
                equal=len(equal), protected=len(protected), rust=timing(fixed), proposed=timing(extra),
                native=timing(rows['native']), native_reverse=timing(reverse(back['native'])),
                views=views), baseline


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff', 'tool'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('scene', choices=('pan', 'reverse', 'trace', 'late', *SCENES))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    self_test()
    rows = fresh(args.scene) if args.scene in SCENES else cases(args.scene)
    baseline = None
    for gop, row in rows:
        data, baseline = trial(args, gop, row, baseline)
        print(json.dumps(data, sort_keys=True), flush=True)
