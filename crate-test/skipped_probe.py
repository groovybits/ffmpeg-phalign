# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure the imprint of a skipped picture. Offline diagnostic, no map edits."""
import argparse
from collections import Counter
from hashlib import sha256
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
from local_mix_probe import H, W, inspect, planes


def opportunity(fast, slow, i, j, step):
    # Presentation times in ms. Offsets between the clocks cancel.
    k, m = i + 2*step, j + step
    if not (0 <= k < len(fast) and 0 <= m < len(slow)):
        return False
    t = fast[i+step]
    dt = step*(t-fast[i])
    span = step*(fast[k]-fast[i])
    return (dt >= 8 and abs(span-2*dt) <= 1 and
            abs(span-step*(slow[m]-slow[j])) <= 1)


def contrast(a, b, i, j, step):
    # Find a high-energy transient in the faster deck alone. Select the tile
    # before looking at the residual. Keep the same tile, channel and direction
    # on the slower deck and at both ends of the interval.
    x, peak, z = [planes(a, i + n*step) for n in range(3)]
    y, other = [planes(b, j + n*step) for n in range(2)]
    energy, dot, paired = (np.zeros((3, 3), dtype='i8') for _ in range(3))
    for p, (start, middle, end, current, distant) in enumerate(zip(x, peak, z, y, other)):
        threshold = 48 if p == 0 else 24
        delta = 2*middle-start-end
        valid = (abs(end-start) <= threshold//4) & (abs(delta) >= 2*threshold)
        residual = current-start
        diff = residual-(distant-end)
        h, w = delta.shape
        for row in range(3):
            for col in range(3):
                cell = np.s_[row*h//3:(row+1)*h//3, col*w//3:(col+1)*w//3]
                mask = valid[cell]
                if np.count_nonzero(mask) < (16 if p == 0 else 4):
                    continue
                d = delta[cell][mask]
                energy[row, col] += (d*d).sum()
                dot[row, col] += (d*residual[cell][mask]).sum()
                paired[row, col] += (d*diff[cell][mask]).sum()
    peak_at = int(energy.argmax())
    power = int(energy.flat[peak_at])
    if not power:
        return None
    # Convert the doubled template to millionths of a single picture change.
    def project(values):
        return int(values.flat[peak_at]) * 2_000_000 // power
    return dict(tile=peak_at, direct=project(dot), temporal=project(paired))


def probe(raw, pts, i, j):
    hits = {}
    for side, (x, y) in enumerate(((i, j), (j, i))):
        for step in (-1, 1):
            if opportunity(pts[side], pts[1-side], x, y, step):
                hits[side, step] = contrast(raw[side], raw[1-side], x, y, step)
    return hits


def summary(hits):
    supported = [s for s in hits.values() if s is not None]
    return dict(clocks=len(hits), supported=len(supported),
                **{k: max([0]+[s[k] for s in supported]) for k in ('direct', 'temporal')})


def new_inputs():
    """Independent moving color chips, fixed and scrolling fields, both directions."""
    yy, xx = np.indices((H, W), dtype='i4')
    n = 96
    ids = list(range(0, n, 2))
    for scroll in (0, 1):
        rng = np.random.PCG64(970023+scroll)
        plate = 66+(rng.random_raw((H//6, W//4)) % 109).astype('i4')
        frames = []
        for t in range(n):
            surface = plate[(yy//6) % len(plate), ((xx+scroll*2*t)//4) % plate.shape[1]]
            a = ((xx-(23+11*t % 196))**2 + (yy-42-abs(t % 26-13))**2 < 30)
            b = (abs(xx-214+9*t % 176) < 4) & (abs(yy-92-abs(t % 32-16)) < 6)
            y = np.where(a, 225, np.where(b, 25, surface))
            u = np.where(a, 45, np.where(b, 199, 100+surface//7))
            v = np.where(a, 198, np.where(b, 47, 165-surface//5))
            frames.append(np.concatenate([y.ravel(), u[::2, ::2].ravel(), v[::2, ::2].ravel()]))
        src = np.array(frames, dtype='u1')
        assert len(set(map(bytes, src))) == n
        track = ((rng.random_raw(n*1600) % 16001).astype('i4')-8000).astype('<i2')
        pts = [[(1000*t+15)//30 for t in ticks] for ticks in (range(n), ids)]
        for crf in (27, 35):
            for side, weight in ((1, 0), (1, 7), (-1, 7), (1, 15), (-1, 15)):
                out = src[ids].copy()
                altered = list(range(10, 38)) if weight else []
                for j in altered:
                    i = ids[j]
                    # Blend the upper moving chip and its field only.
                    for start, h, w in ((0, H, W), (W*H, H//2, W//2), (W*H*5//4, H//2, W//2)):
                        sl = slice(start, start+w*(h//2))
                        out[j, sl] = ((100-weight)*src[i, sl].astype('i4')
                                      + weight*src[i+side, sl].astype('i4')+50)//100
                lookup = {bytes(row): i for i, row in enumerate(src)}
                assert [lookup.get(bytes(row)) for row in out] == [
                    None if j in altered else i for j, i in enumerate(ids)]
                spec = dict(scene='scroll' if scroll else 'fixed', case=f'{side*weight:+d}@{crf}',
                            ids=ids, pts_ms=pts, altered=altered, crf=[21, crf], direction=side,
                            gold=[(i, j) for j, i in enumerate(ids) if j not in altered])
                yield spec, (src, out), (track, track)


def evaluate(args, root, group, spec, video, sound):
    from test_replays import decode
    if group == 'frozen':
        pts = [[round(k*1000/fps) for k in range(len(v))]
               for v, fps in zip(video, spec['fps'], strict=True)]
        paths = [beta_eval.encode(root, *r) for r in
                 zip('ab', video, sound, spec['crf'], spec['fps'], strict=True)]
        gold = beta_cases.eligible(spec)
    else:
        pts = spec['pts_ms']
        paths = [cadence_verify.encode(root, *r) for r in
                 zip('ab', video, sound, pts, spec['crf'], strict=True)]
        gold = set(spec['gold'])
    raw = [decode(p) for p in paths]
    assert list(map(len, raw)) == list(map(len, video))
    triples, extra = inspect(args, paths, raw, pts, root)
    mapped = {(i, j) for i, j, _ in triples}
    initial = mapped-extra
    altered = {(i, j) for i, j in extra if j in spec['altered']}
    counts = Counter(cases=1, eligible=len(gold), missed=len(gold-mapped),
                     correct=len(gold & mapped), accepted=len(mapped),
                     initial_errors=len(initial-gold), modified=len(altered),
                     added_correct=len(extra & gold), other_errors=len(extra-gold-altered))
    rows = []
    for i, j in sorted(extra & gold | altered):
        hits = probe(raw, pts, i, j)
        rev = probe(raw[::-1], pts[::-1], j, i)
        assert hits == {(1-s, d): v for (s, d), v in rev.items()}
        row = dict(scene=spec['scene'], case=spec['case'], i=i, j=j,
                   modified=(i, j) in altered, **summary(hits))
        if row['modified'] and group == 'fresh':
            row['aligned'] = hits.get((0, spec['direction'])) is not None
        if row['modified'] and group == 'cadence':
            assert spec['ids'][j] == i and spec['ids'].count(i) == 1
            side = spec['blend'][3]
            row['expected_step_present'] = (0, side) in hits
            row['expected_step_supported'] = hits.get((0, side)) is not None
            row['step_scores'] = {str(d): v for (s, d), v in hits.items() if s == 0}
            # Restore a single picture. Keep every other edit and encode setting.
            clean = video[1].copy()
            clean[j] = video[0][i]
            assert np.flatnonzero(np.any(clean != video[1], axis=1)).tolist() == [j]
            with TemporaryDirectory(dir=root) as folder:
                tmp = Path(folder)
                path = cadence_verify.encode(tmp, 'clean', clean, sound[1], pts[1], spec['crf'][1])
                twin = [raw[0], decode(path)]
                matched, added = inspect(args, [paths[0], path], twin, pts, tmp)
                row['clean_accepted'] = (i, j) in {r[:2] for r in matched}
                row['clean_added'] = (i, j) in added
                clean_hits = probe(twin, pts, i, j)
                back = probe(twin[::-1], pts[::-1], j, i)
                assert clean_hits == {(1-s, d): v for (s, d), v in back.items()}
                row['restored'] = summary(clean_hits)
        rows.append(row)
    return counts, rows


def audit(rows):
    result = {}
    for label, subset in [('correct', [r for r in rows if not r['modified']]),
                          ('modified', [r for r in rows if r['modified']])]:
        bucket = dict(total=len(subset), timing=sum(bool(x['clocks']) for x in subset),
                      supported=sum(bool(x['supported']) for x in subset))
        for key in ('direct', 'temporal'):
            bucket[key] = dict(above_4pct=sum(x[key] > 40_000 for x in subset),
                               max_ppm=max([0]+[x[key] for x in subset]))
        result[label] = bucket
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bridge', 'cli', 'ff'):
        parser.add_argument(name, type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.bridge))
    os.environ['FRAMEALIGN_FFMPEG'] = str(args.ff)
    report = dict(cadence_sha256=cadence_cases.verify(), frozen_sha256=beta_cases.verify())
    groups, digest = {}, sha256()
    for group, generator in [('cadence', cadence_cases.cases), ('frozen', beta_cases.cases),
                              ('fresh', new_inputs)]:
        totals, records = Counter(), []
        for spec, video, sound in generator():
            if group == 'fresh':
                digest.update(json.dumps(spec, sort_keys=True).encode())
                for arr in (*video, *sound):
                    digest.update(arr.tobytes())
            with TemporaryDirectory() as folder:
                counts, rows = evaluate(args, Path(folder), group, spec, video, sound)
            totals.update(counts)
            records.extend(rows)
        groups[group] = records
        report[group] = dict(matches=totals, scores=audit(records))
        print(group, totals, file=sys.stderr, flush=True)
    assert [report[g]['matches']['cases'] for g in groups] == [16, 24, 20]
    report['fresh_sha256'] = digest.hexdigest()
    changes = [r for r in groups['cadence'] if r['modified']]
    clean = [dict(r['restored'], modified=False) for r in changes if r['clean_accepted']]
    known = [r for g in ('cadence', 'frozen') for r in groups[g] if not r['modified']] + clean
    report['restorations'] = changes
    report['restored_scores'] = audit(clean)['correct']
    report['graphs'] = 2*(60 + len(changes))
    report['screen'] = {}
    for key in ('direct', 'temporal'):
        limit = max([0]+[r[key] for r in known])
        report['screen'][key] = dict(largest_control_ppm=limit,
            modified_above=sum(r[key] > limit for r in changes),
            fresh_correct_above=sum(not r['modified'] and r[key] > limit for r in groups['fresh']),
            fresh_modified_above=sum(r['modified'] and r[key] > limit for r in groups['fresh']))
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
