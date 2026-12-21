# SPDX-License-Identifier: LGPL-2.1-or-later
"""Account separately for new proposals, current matches and known-source probes."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np

from blend_cases import GROUPS, SIZE, cases, read
from blend_controls import reference, selected
from blend_flags import centered, flags
from blend_measure import swap
from blend_grid import Review, color_evidence

PLANES = {'Y': (0, 256, 144), 'Cb': (36864, 128, 72), 'Cr': (46080, 128, 72)}
MARKS = ('chroma_mark', 'luma_mark', 'pulse')
CONTROLS = ('curve', 'test', 'confirm', 'last', 'validation')


def index(row):
    return {(i, j): v for i, j, v in row['observations']}


def near(verdict):
    return any(mode == 'near' for _, mode in verdict)


def overlaps(delta, plane, point):
    base, width, height = PLANES[plane]
    x, y = point
    assert 0 < x < width-1 and 0 < y < height-1
    image = delta[base:base+width*height].reshape(height, width)
    return image[y-1:y+2, x-1:x+2].any()


def grade(total, case, verdict, delta, twin, identical):
    total['modified'] += 1
    total['identical'] += int(identical)
    if verdict is None:
        total['missing'] += 1
        return
    total['flag'] += int(near(verdict))
    if near(twin):
        total['control'] += 1
        return
    for mode in ('center', 'fixed', 'near'):
        localized = any(m == mode and k in PLANES and overlaps(delta, k, point)
                        for (k, m), point in verdict.items())
        total[mode] += int(localized)
        if mode == 'near':
            temporal = any((k, mode) in verdict for k in ('fit', 'weak'))
            credit = localized or (case not in MARKS and temporal)
            total['credit'] += int(credit)
            total['off_target'] += int(near(verdict) and not credit)
            total['same_hit'] += int(credit and identical)


def observe(total, kind, v, review, reverse, i, j):
    total[kind] += 1
    if v is None:
        total[kind + '_missing'] += 1
        return None
    early = flags(v)
    grid, final = review.evaluate(v, i, j)
    total[kind + '_second'] += int(near(final))
    final = color_evidence(final, review.raw, i, j)
    back_grid, back = reverse.evaluate(swap(v), j, i)
    assert grid == back_grid
    assert final == color_evidence(back, reverse.raw, j, i)
    total[kind + '_centered'] += int(near(centered(v)))
    total[kind + '_grid'] += int(near(grid))
    total[kind + '_initial'] += int(near(early))
    total[kind + '_final'] += int(near(final))
    total[kind + '_loose'] += int(('loose', 'trial') in early)
    total[kind + '_weak'] += int(('weak', 'near') in final)
    for mode in ('center', 'fixed', 'near'):
        total[kind + '_' + mode] += int(any((c, mode) in final for c in ('Cb', 'Cr')))
    return final


def audit(out, group, counts, edits, summary):
    known, twins, clean = {}, {}, {}
    if group in CONTROLS:
        with (out/f'controls-{group}.jsonl').open() as src:
            for r in map(json.loads, src):
                assert r['group'] == group
                key = r['case'], r['crf']
                assert key not in known
                known[key] = index(r)
    with (out/'scores'/f'{group}.jsonl').open() as src:
        images = read(out/'cache'/group)
        for row, trial, (meta, raw) in zip(map(json.loads, src), cases(group), images, strict=True):
            assert meta == {k: v for k, v in row.items() if k != 'observations'}
            review, reverse = Review(raw), Review(raw[::-1])
            name, q, left, right, path, _, _, changed, *_ = trial
            assert (group, name, q) == (row['group'], row['case'], row['crf'])
            summary['comparisons'] += 1
            summary['eligible'] += row['eligible']
            for lane in ('native', 'native_reverse'):
                counts[lane].update(row['counts'][lane])
            obs = index(row)
            assert len(obs) == len(row['observations'])
            lanes = dict(row['pairs'])
            control = group in CONTROLS and selected(group, name)
            if control:
                exact = known[name, q]
                if name == reference(group):
                    clean[q] = np.frombuffer(raw[1], dtype=np.uint8).reshape(-1, SIZE)
                    twins[q] = {pair: color_evidence(review.evaluate(v, *pair)[1], raw, *pair)
                                for pair, v in exact.items()}
                lanes['known'] = [(i, j, 'modified' if j in changed else 'unique')
                                  for j, i in enumerate(path)]
                assert all(np.any(left[i] != right[j]) == (j in changed)
                           for j, i in enumerate(path))
            for lane, pairs in lanes.items():
                stats = counts[lane]
                if lane != 'known':
                    assert Counter(k for _, _, k in pairs) == row['counts'][lane]
                for i, j, kind in pairs:
                    v = (exact if lane == 'known' else obs).get((i, j))
                    assert (v is not None) == (2 <= i < len(left)-2 and 2 <= j < len(right)-2)
                    if control and i == path[j] and lane != 'known':
                        assert v == exact.get((i, j))
                    verdict = observe(stats, kind, v, review, reverse, i, j)
                    if kind == 'modified' and control:
                        assert i == path[j] and j in changed
                        twin = twins[q][i, j] if v is not None else {}
                        grade(edits[lane, name], name, verdict, left[i] != right[j],
                              twin, j in row['equal'])
                        if lane == 'extra' and name in ('prev5', 'next5', 'blend5'):
                            observed = np.frombuffer(raw[1], dtype=np.uint8).reshape(-1, SIZE)
                            diff = observed[j] != clean[q][j]
                            summary['weak'] += 1
                            summary['weak_same_edited_samples'] += int(not diff[left[i] != right[j]].any())
                            summary['weak_same_center'] += int(not diff.any())
                            if v is not None:
                                span = slice(j-2, j+3)
                                summary['weak_same_luma_window'] += int(np.array_equal(
                                    observed[span, :36864], clean[q][span, :36864]))
                    if lane == 'extra' and kind == 'unique':
                        for tag in ('protected', 'sound'):
                            if [i, j] in row[tag]:
                                summary[tag] += 1
                                summary[tag+'_flagged'] += int(near(verdict or {}))


def show(groups, out):
    counts, edits, summary = defaultdict(Counter), defaultdict(Counter), Counter()
    for group in groups:
        audit(out, group, counts, edits, summary)
    assert counts['extra']['modified'] == sum(stats['modified'] for (key, _), stats
                                               in edits.items() if key == 'extra')
    print('+'.join(groups), dict(summary))
    for lane, stats in sorted(counts.items()):
        print(lane, {k: v for k, v in sorted(stats.items()) if v})
    for lane in ('extra', 'rust', 'known'):
        total = Counter()
        for (key, name), stats in sorted(edits.items()):
            if key == lane:
                print(lane, name, dict(stats))
                total.update(stats)
        print(lane, 'total', dict(total))
    return counts, edits


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'out'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    all_counts, all_edits = defaultdict(Counter), defaultdict(Counter)
    for batch in (GROUPS[:-4], *((g,) for g in GROUPS[-4:])):
        stats, by_case = show(batch, args.out)
        for lane, data in stats.items():
            all_counts[lane].update(data)
        for (lane, name), data in by_case.items():
            if lane == 'extra':
                bucket = 'blend5' if name in ('next5', 'prev5') else name
                all_edits[bucket].update(data)
    for lane in ('extra', 'rust', 'known'):
        data = all_counts[lane]
        print(lane, 'unique flagged', data['unique_final'], 'of',
              data['unique'] - data['unique_missing'], 'untested', data['unique_missing'])
    for name, data in sorted(all_edits.items()):
        print('extra', name, 'verified', data['credit'], 'of', data['modified'])
    if any(all_counts[lane]['unique_final'] for lane in ('extra', 'rust', 'known')):
        sys.exit('A good pair was flagged. Keep proposals out of scoring.')
