"""Can a local disagreement disprove an apparently aligned 15-frame run?"""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_compound import native
from test_cut_boundary import encode
from test_replays import compare, decode, labels


def propose(a, b):
    """One reciprocal run per bounded clip. Five overlapping 11-frame windows."""
    def windows(block):
        assert 15 <= len(block) <= 96
        y = block[:, 0].reshape(len(block), 16, 2, 16, 2).mean((2, 4))
        y -= y.mean(axis=(1, 2), keepdims=True)
        w = np.lib.stride_tricks.sliding_window_view(y, 11, axis=0)
        w = (w - w.mean(axis=-1, keepdims=True)).reshape(len(w), -1)
        return w / np.maximum(1, np.linalg.norm(w, axis=1, keepdims=True))

    scores = windows(a) @ windows(b).T
    lhs = np.partition(scores, -2, axis=1)[:, -2]
    rhs = np.partition(scores, -2, axis=0)[-2, :]
    candidates = {}
    for i, j in enumerate(scores.argmax(axis=1)):
        s = scores[i, j]
        margin = s - max(lhs[i], rhs[j])
        if s >= .60 and margin >= .02 and scores[:, j].argmax() == i:
            candidates[i+5, int(j)+5] = s * margin
    ranked = []
    for i, j in candidates:
        value = min(candidates.get((i+t, j+t), 0) for t in range(-2, 3))
        if value:
            ranked.append((value, i, j))
    ranked.sort(reverse=True)
    if not ranked or (len(ranked) > 1 and ranked[0][0]-ranked[1][0] < 1e-9):
        return None
    return ranked[0][1:]


def bands(block):
    block = block - block.mean(axis=(2, 3), keepdims=True)
    y = block[:, 0].reshape(15, 16, 2, 16, 2)
    return block[:, 0], y - y.mean(axis=(2, 4), keepdims=True), block[:, 1:]


def phase(x, y):
    """Pool 12 temporal differences and test a one-step shift either way."""
    a, b = [np.diff(v.reshape(15, -1), axis=0) for v in (x, y)]

    def corr(u, v):
        return (u*v).sum() / np.sqrt(max(1, (u*u).sum() * (v*v).sum()))

    p, m, f = [(corr(a[1:13], b[1+d:13+d]) + corr(b[1:13], a[1-d:13-d])) / 2
               for d in (-1, 0, 1)]
    curvature = m - (p+f)/2
    return m, m-max(p, f), (p-f)/(4*max(.001, curvature)), max(p, m, f)


def evidence(a, b):
    tests = [phase(x, y) for x, y in zip(bands(a), bands(b))]
    global_ok = all(m >= .10 and lead > .02 and abs(lag) <= .125
                    for m, lead, lag, _ in tests)
    conflicts = []
    for row in range(4):
        for col in range(4):
            tiles = [t[:, 0, row*8:row*8+8, col*8:col*8+8] for t in (a, b)]
            x, y = [t - t.mean(axis=(1, 2), keepdims=True) for t in tiles]
            _, lead, lag, peak = phase(x, y)
            if peak >= .6 and (lead < -.02 or (lead >= 0 and abs(lag) > .25)):
                conflicts.append(4*row + col)
    return global_ok, conflicts, np.asarray(tests)


def diagnose(x, y):
    center = propose(x, y)
    assert propose(y, x) == (center[::-1] if center else None)
    if center is None:
        return dict(center=None)
    i, j = center
    a, b = x[i-7:i+8], y[j-7:j+8]
    ok, conflicts, stats = evidence(a, b)
    back, other, swapped = evidence(b, a)
    assert (ok, conflicts) == (back, other)
    np.testing.assert_allclose(stats, swapped * [1, 1, -1, 1], atol=1e-10)
    return dict(center=center, global_ok=ok, conflicts=conflicts,
                bands=stats[:, :3].round(6).tolist())


def screen(a, b, pairs):
    """Only test pairs already present. Require the same tile at three centers."""
    votes = {}
    for i, j in pairs:
        if 7 <= i < len(a)-7 and 7 <= j < len(b)-7:
            ok, tiles, _ = evidence(a[i-7:i+8], b[j-7:j+8])
            if ok and tiles:
                votes[i, j] = set(tiles)
    return {(i, j) for (i, j), tiles in votes.items()
            if tiles & votes.get((i-1, j-1), set()) & votes.get((i+1, j+1), set())}


def dial():
    """Fresh control. A radial indicator over an independently moving background."""
    y, x = np.indices((144, 256))
    dx, dy = x-215, y-47
    r = np.hypot(dx, dy)
    out = []
    for t in range(128):
        k = t//2
        field = ((x+3*k)//13 + (y-2*k)//9) % 5
        a = 2*np.pi*t/128
        hand = (abs(dx*np.cos(a)+dy*np.sin(a)) < 4) & (dy*np.cos(a)-dx*np.sin(a) > 0)
        lum = np.where(r < 37, 56+165*hand, 53+33*field)
        cb = np.where(r < 37, 178-84*hand, 95+13*field)[::2, ::2]
        cr = np.where(r < 37, 89+109*hand, 150-11*field)[::2, ::2]
        out.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    result = np.asarray(out, dtype='u1')
    assert len(set(map(bytes, result))) == len(result)
    return result


def source(scene):
    """Background updates every two ticks. The small foreground updates every tick."""
    rng = np.random.default_rng(2351)
    y, x = np.indices((144, 256))
    cells = rng.integers(0, 119, size=(18, 32))
    out = []
    for t in range(128):
        k = t//2
        u = x + 5*k
        tex = cells[(y+2*k)//8 % 18, u//8 % 32]
        if scene == 'quiet':
            tex = cells[y//8, x//8]
            strip = (x < 64) & (y >= 108)
        elif scene == 'badge':
            strip = (x < 64) & (y >= 108)
        else:
            strip = y >= 108
        # A repeating band with one moving marker to distinguish all 128 ticks.
        ticker = 41 + 134*((x + 2*t)//12 % 2) + 29*((x + y + 2*t) % 64 < 9)
        marker = (x//4 == (t % 16)) & ((y-108)//4 == t//16)
        lum = np.where(strip, np.where(marker, 226, ticker), 50 + tex)
        cb = np.where(strip, 96+ticker//5, 84+tex//2)[::2, ::2]
        cr = np.where(strip, 157-ticker//6, 168-tex//2)[::2, ::2]
        out.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    result = np.asarray(out, dtype='u1')
    assert len(set(map(bytes, result))) == len(result)
    return result


def variants(src):
    even = list(range(0, len(src), 2))
    ids = even[4:]
    clean = src[ids]
    yield 'offset', clean, ids
    yield 'odd', src[1::2], list(range(1, len(src), 2))
    replay = ids[:40] + ids[10:22] + ids[40:]
    yield 'replay', src[replay], replay
    for weight in (5, 15, 25):
        mixed = (clean.astype(int)*(100-weight) + src[np.array(ids)+1].astype(int)*weight + 50)//100
        mixed = mixed.astype('u1')
        assert set(map(bytes, mixed)).isdisjoint(map(bytes, src))
        yield 'mix'+str(weight), mixed, [None]*len(ids)
    # Drop four pictures. The first six pictures after the join are altered.
    cut = ids[:24]+ids[28:]
    edited = src[cut]
    for j in range(24, 30):
        edited[j] = (85*src[cut[j]].astype(int)+15*src[cut[j]+2].astype(int)+50)//100
        assert bytes(edited[j]) not in set(map(bytes, src))
        cut[j] = None
    yield 'restart', edited, cut


def trial(cli, ff, scene, case, level, src, dst, ids):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [root/'a.mkv', root/'b.mkv']
        blocks = []
        for path, data, crf in zip(paths, [src, dst], [22, level]):
            thumbnails, pts = encode(path, data, crf, Fraction(30000, 1001))
            assert len(thumbnails) == len(pts) == len(data)
            blocks.append(np.frombuffer(b''.join(thumbnails), 'u1').reshape(-1, 3, 32, 32).astype(float))
        proposal = diagnose(*blocks)
        raw = list(map(decode, paths))
        _, forward = compare(cli, ff, root, paths, raw, False)
        _, reverse = compare(cli, ff, root, paths[::-1], raw[::-1], True)
        assert forward == {(j, i, d) for i, j, d in reverse}
        baseline = native(ff, *paths)
        pairs = {(i, j) for i, j, _ in forward}
        veto = screen(*blocks, pairs)
        back = screen(*blocks[::-1], {(j, i) for i, j in pairs})
        assert veto == {(j, i) for i, j in back}
    return dict(scene=scene, case=case, crf=level, proposal=proposal,
                left=list(range(0, len(src)*2, 2)), right=ids,
                shared=sorted(pairs), native=baseline, withheld=sorted(veto))


def summarize(rows):
    totals = Counter()
    for row in rows:
        unique, repeats = labels(row['left'], row['right'])
        totals.update(comparisons=1, eligible=len(unique))
        for version in ('shared', 'native'):
            pairs = set(map(tuple, row[version]))
            assert len(pairs) == len(row[version])
            assert all(0 <= i < len(row["left"]) and 0 <= j < len(row["right"]) for i, j in pairs)
            totals[version+'_correct'] += len(pairs & unique)
            totals[version+'_missed'] += len(unique - pairs)
            totals[version+'_repeat'] += len(pairs & repeats)
            totals[version+'_off'] += len(pairs - unique - repeats)
        veto = set(map(tuple, row['withheld']))
        assert veto <= set(map(tuple, row['shared']))
        totals['withheld_correct'] += len(veto & unique)
        totals['withheld_repeat'] += len(veto & repeats)
        totals['withheld_off'] += len(veto - unique - repeats)
        empty = not row['shared']
        totals['empty'] += int(empty)
        p = row['proposal']
        if p['center'] is None:
            continue
        key = tuple(p['center'])
        score = 'correct' if key in unique else 'repeat' if key in repeats else 'off'
        for name, flag in [('motion', True), ('global', p['global_ok']),
                           ('local', p['global_ok'] and not p['conflicts'])]:
            if flag:
                totals[name+'_'+score] += 1
                if empty:
                    totals['empty_'+name+'_'+score] += 1
    return dict(sorted(totals.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cli', type=Path)
    parser.add_argument('ff', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions to run verification")
    rows = []
    for scene in ('strip', 'badge', 'quiet', 'dial'):
        src = dial() if scene == 'dial' else source(scene)
        for case, target, ids in variants(src):
            for level in (28, 39):
                rows.append(trial(args.cli.resolve(), args.ff.resolve(), scene, case,
                                  level, src[::2], target, ids))
    result = dict(totals=summarize(rows), rows=rows)
    with args.output.open('x') as f:
        json.dump(result, f, separators=(',', ':'))
        f.write('\n')
    print(result['totals'])


if __name__ == '__main__':
    main()
