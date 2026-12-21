# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare a regional mixture warning with one-frame reversions under the same encoder."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

import beta_cases
import beta_eval
import cadence_cases
import cadence_verify
from regional_verify import check_graph, comparison

W, H = cadence_cases.W, cadence_cases.H
Y = W*H


def planes(raw, index):
    flat = np.frombuffer(raw[index], dtype='u1').astype('i4')
    assert flat.size == Y*3//2
    return [flat[:Y].reshape(H, W), flat[Y:Y*5//4].reshape(H//2, W//2),
            flat[Y*5//4:].reshape(H//2, W//2)]


def slope(delta, residual, mask, minimum):
    # Millionths of a step. Missing evidence cannot trigger a veto.
    if np.count_nonzero(mask) < minimum:
        return 0
    d = delta[mask]
    dot = int((d * residual[mask]).sum(dtype='i8'))
    energy = int((d*d).sum(dtype='i8'))
    return max(0, dot * 1_000_000 // energy)


def directional(a, i, b, j):
    """A neighbor of a may be imprinted in b. No timestamps or labels enter the score."""
    whole, tile_y, tile_uv = 0, 0, 0
    if 0 < i < len(a)-1:
        frames = [planes(a, t) for t in (i-1, i, i+1)] + [planes(b, j)]
        for plane, (before, x, after, y) in enumerate(zip(*frames)):
            residual = y-x
            threshold, minimum = (48, 16) if plane == 0 else (24, 4)
            for near, far in ((before, after), (after, before)):
                # Demand strong change in only one temporal direction.
                delta = near-x
                support = (abs(delta) >= threshold) & (abs(far-x) <= threshold//4)
                if plane == 0:
                    whole = max(whole, slope(delta, residual, support, minimum))
                h, w = delta.shape
                for r in range(3):
                    for c in range(3):
                        tile = np.s_[r*h//3:(r+1)*h//3, c*w//3:(c+1)*w//3]
                        score = slope(delta[tile], residual[tile], support[tile], minimum)
                        if plane == 0:
                            tile_y = max(tile_y, score)
                        else:
                            tile_uv = max(tile_uv, score)
    return dict(whole_y=whole, grid_y=tile_y, grid_uv=tile_uv, grid_yuv=max(tile_y, tile_uv))


def evidence(raw, position):
    i, j = position
    left = directional(raw[0], i, raw[1], j)
    right = directional(raw[1], j, raw[0], i)
    return {k: max(left[k], right[k]) for k in left}


def inspect(args, paths, raw, pts, root):
    from test_replays import FLAGS
    from regional_verify import invoke
    for step in (1, -1):
        files = paths[::step]
        times = pts[::step]
        data = comparison(args.cli, files, True)
        triples = cadence_verify.pairs(data, times)
        recovered = set(map(tuple, data['regional']['added']))
        flags = [*FLAGS, '--guard-replays', '--guard-chroma']
        base = json.loads(invoke([args.cli, *flags, *files], (0, 2)).stdout)
        locked = cadence_verify.pairs(base, times)
        assert locked <= triples
        assert {row[:2] for row in triples-locked} == recovered
        check_graph(args.ff, files, raw[::step], data, True, root)
        if step == 1:
            forward = triples, recovered
        else:
            assert forward == ({(j, i, d) for i, j, d in triples},
                               {(j, i) for i, j in recovered})
    return forward


def study(args, spec, video, audio, root, cadence):
    from test_replays import decode
    if cadence:
        pts = spec['pts_ms']
        gold = set(spec['gold'])
        rows = zip('ab', video, audio, pts, spec['crf'], strict=True)
        paths = [cadence_verify.encode(root, *r) for r in rows]
    else:
        pts = [[round(t*1000/rate) for t in range(len(v))]
               for v, rate in zip(video, spec['fps'], strict=True)]
        gold = beta_cases.eligible(spec)
        rows = zip('ab', video, audio, spec['crf'], spec['fps'], strict=True)
        paths = [beta_eval.encode(root, *r) for r in rows]
    raw = [decode(p) for p in paths]
    assert list(map(len, raw)) == list(map(len, video))
    triples, recovered = inspect(args, paths, raw, pts, root)
    positions = {r[:2] for r in triples}
    added_good = recovered & gold
    changed = {p for p in recovered if p[1] in spec['altered']}
    fixed = dict(eligible=len(gold), correct=len(gold & positions), accepted=len(positions),
                 initial_ineligible=len((positions-recovered)-gold),
                 correct_recovery=len(added_good), modified_recovery=len(changed),
                 other_ineligible_recovery=len(recovered-gold-changed))
    controls = [evidence(raw, p) for p in sorted(added_good)]
    twins = []
    if cadence:
        for i, j in sorted(changed):
            assert spec['ids'][j] == i and spec['ids'].count(i) == 1
            clean = video[1].copy()
            clean[j] = video[0][i]
            assert np.flatnonzero(np.any(clean != video[1], axis=1)).tolist() == [j]
            assert sum(np.array_equal(v, clean[j]) for v in clean) == 1
            with TemporaryDirectory(dir=root) as folder:
                tmp = Path(folder)
                path = cadence_verify.encode(tmp, 'restored', clean, audio[1], pts[1], spec['crf'][1])
                twin = [raw[0], decode(path)]
                restored, extra = inspect(args, [paths[0], path], twin, pts, tmp)
            altered_ticks = [k for k, (a, b) in enumerate(zip(raw[1], twin[1], strict=True)) if a != b]
            accepted = (i, j) in {r[:2] for r in restored}
            twins.append(dict(scene=spec['scene'], case=spec['case'], i=i, j=j,
                              target_changed=j in altered_ticks, decoded_changes=len(altered_ticks),
                              restored_accepted=accepted, restored_regional=(i, j) in extra,
                              mixed=evidence(raw, (i, j)), restored=evidence(twin, (i, j))))
    return fixed, controls, twins


def summarize(twins, fixed, held):
    by_case = {}
    for name in sorted({row['case'] for row in twins}):
        group = [row for row in twins if row['case'] == name]
        by_case[name] = dict(targets=len(group), changed_target=sum(r['target_changed'] for r in group),
                             changed_only_target=sum(r['decoded_changes'] == 1 and r['target_changed'] for r in group),
                             clean_accepted=sum(r['restored_accepted'] for r in group),
                             clean_regional=sum(r['restored_regional'] for r in group))
    metrics = {}
    for key in ('whole_y', 'grid_y', 'grid_uv', 'grid_yuv'):
        clean = [r['restored'][key] for r in twins if r['restored_accepted']]
        mixed = [r['mixed'][key] for r in twins]
        other = [row[key] for row in fixed+held]
        ceiling = max(clean+other, default=0)
        # Strict > only. The ceiling is an in-sample upper bound on zero-loss
        # rejections by a scalar cutoff. It is not a recommended threshold.
        metrics[key] = dict(
            higher=sum(r['mixed'][key] > r['restored'][key] for r in twins),
            equal=sum(r['mixed'][key] == r['restored'][key] for r in twins),
            lower=sum(r['mixed'][key] < r['restored'][key] for r in twins),
            above_all_correct=sum(v > ceiling for v in mixed), largest_correct_ppm=ceiling,
            at_four_percent=dict(modified_flagged=sum(v > 40_000 for v in mixed),
                                 restored_lost=sum(v > 40_000 for v in clean),
                                 cadence_lost=sum(r[key] > 40_000 for r in held),
                                 frozen_lost=sum(r[key] > 40_000 for r in fixed)))
    return by_case, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bridge', 'cli', 'ff'):
        parser.add_argument(name, type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    sys.path.insert(0, str(args.bridge))
    os.environ['FRAMEALIGN_FFMPEG'] = str(args.ff)
    result = dict(cadence_sha256=cadence_cases.verify(), frozen_sha256=beta_cases.verify())
    controls = {}
    twins = []
    for name, generator in (('cadence', cadence_cases), ('frozen', beta_cases)):
        totals, controls[name] = Counter(), []
        for spec, video, audio in generator.cases():
            with TemporaryDirectory() as folder:
                counts, good, paired = study(args, spec, video, audio, Path(folder), name == 'cadence')
            totals.update(counts)
            totals.update(cases=1)
            controls[name].extend(good)
            twins.extend(paired)
        result[name] = totals
        print(name, totals, file=sys.stderr, flush=True)
    assert result['frozen']['cases'] == 24 and result['cadence']['cases'] == 16
    result['graphs'] = 2*(40 + len(twins))
    result['by_case'], result['warnings'] = summarize(twins, controls['frozen'], controls['cadence'])
    result['restorations'] = twins
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
