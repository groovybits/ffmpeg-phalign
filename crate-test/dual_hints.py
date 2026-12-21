# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare two visual guesses with a visual guess and a sound hint. Diagnostic only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from compressed_hints import cases, choices, encode, features, reverse, sources, visual


def alternatives(pts, fixed, hints, sound):
    # Freeze the previous primary and corroborated single-slot controls.
    primary, acoustic, supported = choices(pts, fixed, hints, sound, True)
    anchors = sorted(fixed)
    second, assisted = set(), set()
    by_row = dict(acoustic)
    for i, first in sorted(primary):
        earlier = [(p, q) for p, q in anchors if p < i]
        later = [(p, q) for p, q in anchors if p > i]
        lo = max(0, i-64, earlier[-1][1]+1 if earlier else 0)
        hi = min(len(pts[1]), i+65, later[0][1] if later else len(pts[1]))
        assert lo <= first < hi
        if hi-lo < 2:
            continue
        # Try the offset of the opposite video lock. If unavailable, use the
        # closest unused position. A unique different sound hint may take slot two.
        edges = [i+q-p for p, q in earlier[-1:] + later[:1]
                 if abs(p-i) <= 64 and lo <= i+q-p < hi and i+q-p != first]
        other = max(edges, key=lambda j: abs(j-first)) if edges else (
            first-1 if first > lo else first+1)
        candidate = by_row[i]
        assert lo <= candidate < hi
        second.add((i, other))
        assisted.add((i, candidate if candidate != first else other))
    assert len(assisted) == len(second) and not primary & (second | assisted)
    return dict(primary=primary, supported=supported, edges=second, sound=assisted)


def fits(pair, locks):
    i, j = pair
    return all((i-p)*(j-q) > 0 for p, q in locks)


def noncrossing(candidates, locked):
    pool = {pair for pair in candidates if fits(pair, locked)}
    return {pair for pair in pool if fits(pair, pool - {pair})}


def solve(raw, timing, fixed, hints, sound):
    f = alternatives(timing, fixed, hints, sound)
    r = alternatives(timing[::-1], reverse(fixed), reverse(hints), reverse(sound))
    a, b = map(features, raw)
    # Evaluate each distinct proposal once per direction across the experiment.
    # Both two-slot arms get exactly the same number of candidate checks.
    good = {(i, j) for i, j in set.union(*f.values()) if visual(a, b, i, j)}
    back = {(j, i) for i, j in set.union(*r.values()) if visual(b, a, i, j)}
    rows = {}
    for key in ('primary', 'supported', 'edges', 'sound'):
        pair_set = f[key] & reverse(r[key])
        keep = set()
        if key in ('edges', 'sound'):
            pair_set = (f['primary'] | f[key]) & reverse(r['primary'] | r[key])
            keep = rows['primary']
        # Never let a secondary candidate displace a verified primary pair.
        rows[key] = keep | noncrossing(pair_set & good & back, fixed | keep)
        assert rows[key] >= keep and not fixed & rows[key]
        order = sorted(fixed | rows[key])
        assert all(i < p and j < q for (i, j), (p, q) in zip(order, order[1:]))
    slots = [len(f[k])+len(r[k]) for k in ('primary', 'edges', 'sound')]
    assert slots[1] == slots[2]
    redirects = len(f['sound'] - f['edges']) + len(r['sound'] - r['edges'])
    return rows, (slots[0], slots[1], redirects)


def measure_with_report(args, paths, decoded, dest):
    from test_audioalign import FLAGS, run
    from test_gap_trace import check_filter
    from test_parity import filters
    flags = [*FLAGS, '--guard-replays', '--guard-chroma', '--scenes', '--trace-gaps']
    report = json.loads(run([args.cli, *flags, *paths], allowed=(0, 2)).stdout)
    pts = [report[k+'_timing']['pts_us'] for k in ('left', 'right')]
    assert pts == [[round(i*1000/30)*1000 for i in range(len(v))] for v in decoded]
    check_filter(args.ff, paths, report, decoded, dest, True)
    native, _ = filters(args.ff, 'phalign=window=32:sadd=1', *paths)
    audio = json.loads(run([args.cli, '--audio-fingerprints', *paths]).stdout)
    assert audio['scored'] is False
    fixed = {(i, j) for i, j, _ in report['pairs']}
    hints = {(i, j) for i, j, *_ in report['gap_hints']['rows']}
    rows, slots = solve(decoded, pts, fixed, hints, audio['anchors_us'])
    rows.update(rust=fixed, native={(i, j) for i, j, _ in native})
    return rows, slots, report


def measure(args, paths, decoded, dest):
    return measure_with_report(args, paths, decoded, dest)[:2]


def controls():
    left = sources(2)
    for crf in (31, 37):
        for label, ids, x, y in cases(2):
            right = left[ids]
            modified = set()
            if label == 'ticker':
                for j, frame in enumerate(right):
                    frame[:256*144].reshape(144, 256)[124:132, 8+j:40+j] = 232
                modified.update(range(len(ids)))
            yield label, crf, left, right, ids, x, y, modified


def challenges():
    from test_replays import moving
    # A fresh textured background with a small, curved meter trace.
    ref = moving(199517, 96)
    for i in range(15, 81):
        ref[i] = ref[14]
        y = ref[i, :256*144].reshape(144, 256)
        x, row = 22+3*(i-15), 65+round(20*np.cos(i/10))
        y[row:row+6, x:x+4] = 221
        y[row+2:row+4, x-2:x+6] = 29
    assert len(set(map(bytes, ref))) == len(ref)
    base = list(range(len(ref)))
    joint = base[:29] + base[36:]
    double = base[:25] + base[30:58] + base[63:]
    audio = np.random.default_rng(28807).integers(-10500, 10500, (len(ref), 1600))
    for crf in (29, 38):
        for label in ('clean', 'joint', 'two_cuts', 'late', 'blend5', 'blend25',
                      'dissolve', 'loop_b', 'loop_both', 'luma_mark', 'chroma_mark'):
            left = ref.copy()
            ids = joint
            if label == 'clean':
                ids = base
            if label == 'two_cuts':
                ids = double
            if label == 'loop_b':
                ids = base[:52] + base[36:52] + base[52:]
            if label == 'loop_both':
                left[52:68] = left[36:52]
                ids = base
            right = left[ids]
            edited = set()
            if label.startswith('blend') or label == 'dissolve':
                for j in range(35, 53):
                    weight = {'blend5': 5, 'blend25': 25}.get(label, (j-34)*5)
                    i = ids[j]
                    # Mix adjacent samples, or transition to a different moment.
                    k = i + (14 if label == 'dissolve' else 1)
                    right[j] = ((100-weight)*left[i].astype('u2') +
                                weight*left[k].astype('u2') + 50)//100
                    edited.add(j)
            if label.endswith('_mark'):
                for j, frame in enumerate(right):
                    if label == 'chroma_mark':
                        cb = frame[256*144:256*144+128*72].reshape(72, 128)
                        cb[8:11, 100-j%7:103-j%7] = 194
                    else:
                        frame[:256*144].reshape(144, 256)[112:118, 148+j:154+j] = 217
                    edited.add(j)
            y = audio[base[:42]+base[49:]] if label == 'late' else audio[ids]
            yield label, crf, left, right, ids, audio, y, edited


def authored_path(ids):
    """In these fixtures later occurrences of the same index were inserted."""
    seen = set()
    path = []
    for i in ids:
        path.append(None if i in seen else i)
        seen.add(i)
    return path


def trial(args, case):
    from test_replays import decode
    label, crf, left, right, ids, x, y, modified = case
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [encode(root, 'a', left, x, 20), encode(root, 'b', right, y, crf)]
        decoded = [decode(p) for p in paths]
        assert list(map(len, decoded)) == [len(left), len(right)]
        rows, slots = measure(args, paths, decoded, root/'f')
        back, backward = measure(args, paths[::-1], decoded[::-1], root/'r')
        assert slots == backward
        for key in rows.keys() - {'native'}:
            assert rows[key] == reverse(back[key]), (label, crf, key)
        rows['native_reverse'] = reverse(back['native'])

    # Use the known lineage only after all predictions, never infer eligibility
    # from the compressed pictures. A modified frame stays modified after rounding.
    a, b = list(map(bytes, left)), list(map(bytes, right))
    ca, cb = Counter(a), Counter(b)
    assert all(a[i] == b[j] for j, i in enumerate(ids) if j not in modified)
    gold = {(i, j) for j, i in enumerate(ids) if j not in modified and ca[a[i]] == cb[b[j]] == 1}
    path = authored_path(ids)
    out = dict(case=label, crf=crf, eligible=len(gold), slots=slots, modified=len(modified),
               native_difference=len(rows['native'] ^ rows['native_reverse']))
    for key, pairs in rows.items():
        changed = {(i, j) for i, j in pairs if j in modified}
        wrong = {(i, j) for i, j in pairs-changed if a[i] != a[ids[j]]}
        repeats = pairs - changed - wrong - gold
        # Wrong copies are a subset of ambiguity. A shifted blend is still modified.
        out[key] = [len(pairs & gold), len(wrong), len(changed), len(repeats),
                    sum(i != path[j] for i, j in repeats), sum(i != ids[j] for i, j in changed)]
        assert sum(out[key][:4]) == len(pairs)
    for key in ('edges', 'sound'):
        out[key+'_primary_lost'] = len((rows['primary'] - rows[key]) & gold)
        assert out[key+'_primary_lost'] == 0
    out['sound_gain'] = len((rows['sound'] - rows['edges']) & gold)
    out['sound_loss'] = len((rows['edges'] - rows['sound']) & gold)
    out['old_losses'] = sorted((rows['primary'] - rows['supported']) & gold)
    if label in ('joint', 'late'):
        start = next(j for j, i in enumerate(ids) if i != j)
        for k in ('rust', 'primary', 'supported', 'edges', 'sound'):
            matched = gold & (rows[k] | rows['rust'])
            out[k+'_delay'] = min((j-start for i, j in matched if j >= start), default=None)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('--fresh', action='store_true', help='Use the separate challenge cases')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    for case in (challenges() if args.fresh else controls()):
        print(json.dumps(trial(args, case)), flush=True)


if __name__ == '__main__':
    main()
