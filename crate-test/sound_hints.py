# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare acoustic and video proposals on a lossless edit with a quiet patch."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np


def suggests(t, u, anchors):
    # Both timelines must bracket the proposed instant. Times are microseconds.
    nearby = [(x-t, y-u) for x, y in anchors if abs(x-t) <= 90000 and abs(y-u) <= 90000
              and abs((y-u)-(x-t)) <= 6000]
    return any(max(a, b) < 0 for a, b in nearby) and any(min(a, b) > 0 for a, b in nearby)


def maps(args, paths, raw, dest):
    from test_audioalign import FLAGS, run
    from test_gap_trace import check_filter
    from test_parity import filters

    flags = [*FLAGS, '--guard-replays', '--guard-chroma', '--scenes', '--trace-gaps']
    report = json.loads(run([args.cli, *flags, *paths], allowed=(0, 2)).stdout)
    times = [report[k+'_timing']['pts_us'] for k in ('left', 'right')]
    assert times == [[round(i*1000/30)*1000 for i in range(len(v))] for v in raw]
    check_filter(args.ff, paths, report, raw, dest, True)
    native, _ = filters(args.ff, 'phalign=window=32:sadd=1', *paths)
    sound = json.loads(run([args.cli, '--audio-fingerprints', *paths]).stdout)
    assert sound['scored'] is False
    existing = {(i, j) for i, j, _ in report['pairs']}
    trace = {(i, j) for i, j, *_ in report['gap_hints']['rows']}
    left = {i for i, j in existing}
    right = {j for i, j in existing}
    acoustic = {(i, j) for i, t in enumerate(times[0]) if i not in left
                for j, u in enumerate(times[1]) if j not in right
                and suggests(t, u, sound['anchors_us'])}

    # Control for the extra information supplied by full pictures alone.
    a, b = raw
    x, y = Counter(a), Counter(b)
    index = {f: j for j, f in enumerate(b) if y[f] == 1 and j not in right}
    exact = {(i, index[f]) for i, f in enumerate(a)
             if i not in left and x[f] == 1 and f in index}
    exact = {(i, j) for i, j in exact if all((i-p)*(j-q) > 0
             for p, q in existing | exact if (p, q) != (i, j))}
    return [existing, {(i, j) for i, j, _ in native}, trace, acoustic, exact,
            trace & exact, acoustic & exact, (trace | acoustic) & exact]


def verify(args, root):
    from test_audioalign import movie, moving
    from test_replays import decode

    v = moving(60419, 90)
    for i in range(18, 72):
        v[i] = v[17]
        plane = v[i, :256*144].reshape(144, 256)
        x = 36+2*(i-18)
        plane[64:67, x:x+3] = 222
    v[40:46] = v[40]
    a = np.random.default_rng(3971).integers(-9000, 9000, 90*1600)
    idx = list(range(90))
    crop = idx[:31]+idx[37:]
    joined = a.reshape(-1, 1600)[crop].ravel()
    burst = np.tile(a[:4800], 30)
    shifted = np.r_[np.zeros(4800), a]
    unique = Counter(map(bytes, v))
    totals = [0]*7
    print('case eligible rust native trace acoustic visual_only verified_trace verified_audio union')
    for name, ids, x, y in [
        ('clean', idx, a, a), ('joint', crop, a, joined), ('picture', crop, a, a),
        ('sound', idx, a, joined), ('shifted', idx, a, shifted), ('mute', crop, a, a*0),
        ('loop', idx, burst, burst), ('other', idx, a, np.roll(a[::-1], 7)),
        ('hold', idx[:34]+[33]*3+idx[34:], a, a), ('ticker', crop, a, joined),
    ]:
        b = v[ids]
        if name == 'ticker':
            for j, f in enumerate(b):
                f[130*256+5+j:130*256+24+j] = 23
        paths = [movie(root, name+'a', v, x), movie(root, name+'b', b, y)]
        raw = [list(decode(p)) for p in paths]
        assert raw == [list(map(bytes, v)), list(map(bytes, b))]
        forward = maps(args, paths, raw, root/(name+'forward'))
        backward = maps(args, paths[::-1], raw[::-1], root/(name+'backward'))
        for s, r in zip(forward, backward, strict=True):
            assert s == {(j, i) for i, j in r}

        # Source identity enters only here, after the measurements.
        counts = Counter(ids)
        gold = {(i, j) for j, i in enumerate(ids)
                if unique[bytes(v[i])] == counts[i] == 1 and np.array_equal(v[i], b[j])}

        def score(matches):
            correct = len(matches & gold)
            wrong = sum(ids[j] != i for i, j in matches)
            return correct, wrong, len(matches)-correct-wrong

        print(name, len(gold), *[score(f) for f in forward], flush=True)
        assert forward[-1] <= gold and not forward[-1] & forward[0]
        if name != 'ticker':
            values = [len(gold), len(forward[0] & gold), len(forward[4]), len(forward[5]),
                      len(forward[6]), len(forward[7]), score(forward[3])[1]]
            totals = [x+y for x, y in zip(totals, values)]
    print('Eligible, matched, exhaustive, verified trace, verified audio, union, wrong raw audio', *totals)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    options = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(options.research_filter))
    with TemporaryDirectory() as folder:
        verify(options, Path(folder))
