# SPDX-License-Identifier: LGPL-2.1-or-later
"""Can a five-picture test distinguish a single restored center inside a blend?"""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

from blend_cases import SIZE, cases, predictions
from blend_grid import Review, color_evidence
from blend_measure import evaluate, swap
from blend_report import near
from dual_hints import encode

HERE = Path(__file__).resolve().parent
GROUPS = ('curve', 'test', 'confirm', 'last', 'validation', 'fresh')
Y = 256*144


def inputs(group):
    if group == 'fresh':
        from restore_inputs import fresh
        yield from fresh()
    else:
        for trial in cases(group):
            if trial[0] in ('blend5', 'prev5', 'next5'):
                yield trial


def classify(tool, raw, i, j):
    # The frozen probe receives no labels. Check both orders, including
    # the motion grid and the final one-sided color test.
    samples = [b''.join(frames[k-2:k+3]) for frames, k in zip(raw, (i, j), strict=True)]
    a, b = [evaluate(tool, order, [(2, 2)])[0] for order in (samples, samples[::-1])]
    assert a == swap(b)

    def verdict(v, order):
        result = Review(order).evaluate(v, 2, 2)[1]
        return color_evidence(result, order, 2, 2)

    result = verdict(a, samples)
    assert result == verdict(b, samples[::-1])
    return near(result)


def evidence(before, after, j):
    """Which decoded planes change when only source B[j] is restored?"""
    assert len(before) == len(after) and 2 <= j < len(before)-2

    def changed(k):
        one, two = before[k], after[k]
        assert len(one) == len(two) == SIZE
        return ''.join(key for key, p, q in [('Y', 0, Y), ('U', Y, Y+Y//4),
                                              ('V', Y+Y//4, SIZE)] if one[p:q] != two[p:q])

    center = changed(j)
    window = ''.join(changed(k) for k in range(j-2, j+3))
    if before == after:
        return 'identical_clip'
    if not window:
        return 'outside_only'
    if not center:
        return 'neighbors_only'
    if 'Y' not in window:
        return 'color_window_only'
    if 'Y' not in center:
        return 'color_center_only'
    return 'luma_center'


def counts(pairs, path, edits):
    good = {(i, j) for j, i in enumerate(path) if j not in edits}
    modified = {(path[j], j) for j in edits}
    return dict(correct=len(pairs & good), missed=len(good - pairs), eligible=len(good),
                altered=len(pairs & modified), wrong=len(pairs - good - modified),
                emitted=len(pairs))


def inspect(args, group, trial):
    from test_replays import decode
    name, q, left, right, path, x, y, edits, _, gop = trial
    assert len(set(path)) == len(path) == len(right)
    assert len(set(map(bytes, left))) == len(left)
    assert len(set(map(bytes, right))) == len(right)
    assert {j for j, i in enumerate(path) if not np.array_equal(left[i], right[j])} == edits
    assert not {bytes(right[j]) for j in edits}.intersection(map(bytes, left))

    with TemporaryDirectory() as folder:
        d = Path(folder)
        a = encode(d, 'ref', left, x, 20)
        b = encode(d, 'mix', right, y, q, gop=gop)
        raw = [decode(a), decode(b)]
        assert list(map(len, raw)) == [len(left), len(right)]
        maps = predictions(args, [a, b], raw, d)
        lanes = {k: counts(maps[k], path, edits)
                 for k in ('extra', 'rust', 'native', 'native_reverse')}
        proposals = {j for i, j in maps['extra'] if j in edits and i == path[j]}
        targets = edits if group == 'fresh' else proposals
        records = []
        for j in sorted(targets):
            i = path[j]
            assert 2 <= i < len(left)-2 and 2 <= j < len(right)-2
            # Keep both neighboring edits, sound, timestamps and encoder options.
            # Encode the complete stream again so prediction can propagate.
            restored = right.copy()
            restored[j] = left[i]
            assert np.flatnonzero(np.any(restored != right, axis=1)).tolist() == [j]
            with TemporaryDirectory(dir=d) as part:
                root = Path(part)
                alt = encode(root, 'one', restored, y, q, gop=gop)
                control = [raw[0], decode(alt)]
                kind = evidence(raw[1], control[1], j)
                flagged = classify(args.probe, raw, i, j)
                alarm = classify(args.probe, control, i, j)
                if kind in ('identical_clip', 'outside_only'):
                    assert flagged == alarm
                item = dict(i=i, j=j, proposed=j in proposals, kind=kind,
                            flagged=flagged, restored_alarm=alarm)
                if alarm or kind == 'identical_clip':
                    # Check whether the correct center actually reaches the
                    # proposal screen after restoration.
                    updated = predictions(args, [a, alt], control, root)
                    if kind == 'identical_clip':
                        assert all(updated[k] == maps[k] for k in maps)
                    item['restored_proposal'] = (i, j) in updated['extra']
                    item['restored_released'] = (i, j) in updated['rust']
                records.append(item)
    return dict(group=group, case=name, crf=q, counts=lanes, targets=records)


def report(rows):
    for scope in ('curve', 'historical', 'fresh'):
        selected = [r for r in rows if r['group'] == scope or
                    (scope == 'historical' and r['group'] != 'fresh')]
        if not selected:
            continue
        tests = [t for row in selected for t in row['targets']]
        print(scope, len(selected), 'comparisons', len(tests), 'centers', file=sys.stderr)
        for lane in ('rust', 'native', 'native_reverse', 'extra'):
            print(lane, dict(sum((Counter(r['counts'][lane]) for r in selected), Counter())),
                  file=sys.stderr)
        print('evidence', dict(Counter(t['kind'] for t in tests)), file=sys.stderr)
        print('alerts before/after', dict(Counter((t['flagged'], t['restored_alarm'])
                                                  for t in tests)), file=sys.stderr)
        print('restored alerts on correct proposals',
              sum(t['restored_alarm'] and t['restored_proposal'] for t in tests),
              'on released', sum(t['restored_alarm'] and t['restored_released'] for t in tests),
              file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('research_filter', 'cli', 'ff'):
        parser.add_argument(name, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('--groups', nargs='+', choices=GROUPS, default=GROUPS)
    args = parser.parse_args()
    if not __debug__ or len(set(args.groups)) != len(args.groups):
        parser.error('Enable assertions and select each group only once')
    sys.path.insert(0, str(args.research_filter))
    with TemporaryDirectory() as tmp:
        for name, attr in [('repeat_scan', 'tool'), ('repeat_patch', 'patch'),
                           ('blend_triplet', 'probe')]:
            binary = Path(tmp)/name
            subprocess.run(['rustc', '--edition', '2021', '-Dwarnings', '-O',
                            HERE/(name+'.rs'), '-o', binary], check=True)
            setattr(args, attr, binary)
        rows = []
        for group in args.groups:
            for trial in inputs(group):
                row = inspect(args, group, trial)
                rows.append(row)
                print(json.dumps(row, sort_keys=True), flush=True)
        report(rows)


if __name__ == '__main__':
    main()
