# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reject new ambiguous, mixed or wrong-time pairs on synthetic chroma controls.

First run test_chroma_guard.py CLI13 FF13 chroma.json with the baseline
tools. Then run regional_chroma.py FILTER_SOURCE CLI13 CLI14 FF14 chroma.json.
The default checks 198 original and 72 same-origin comparisons. Each case
counts once after checking both orders. FFmpeg graphs run on every addition.
"""
import argparse
from collections import Counter
from fractions import Fraction
from itertools import chain, product
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from regional_verify import check_graph, comparison, invoke


SCENES = ('strip', 'badge', 'quiet', 'dial', 'crossing', 'score', 'sweep', 'color_clock', 'orbit')
EDITS = ('mix5', 'mix15', 'mix25', 'restart')
ORIGINS = set(product(SCENES, EDITS, (28, 39)))


def controls(chroma, baseline):
    """Verify the saved identities and derive new controls before encoding."""
    saved = json.loads(baseline.read_text())
    rows = saved['rows']
    assert len(rows) == 198 and saved['totals']['all'] == chroma.summarize(rows)
    seen, trimmed = set(), set()
    inputs = chain(chroma.inputs(), chroma.extra(), chroma.fresh(), chroma.one_plane(),
                   chroma.challenges(), chroma.controls())
    for item, row in zip(inputs, rows, strict=True):
        scene, case, crf, src, target, left, right = item
        key = scene, case, crf
        assert key == (row['scene'], row['case'], row['crf']) and key not in seen
        seen.add(key)
        assert (left, right) == (row['left'], row['right']), key
        assert None not in left and len(src) == len(left) and len(target) == len(right)
        fixed = set(map(tuple, row['guarded']))
        assert len(fixed) == len(row['guarded'])
        assert all(0 <= i < len(src) and 0 <= j < len(target) for i, j in fixed)
        yield 'original', key, src, target, left, right, fixed
        if key in ORIGINS:
            # test_two_clocks.variants starts the candidate at the fifth
            # even frame. Encode the trimmed reference from scratch so both
            # start at that instant. Preserve authored IDs and the restart cut.
            assert left == list(range(0, 128, 2))
            if case == 'restart':
                assert right == left[4:28] + [None]*6 + left[38:]
            else:
                assert right == [None]*60
            trimmed.add(key)
            yield 'same-origin', key, src[4:], target, left[4:], right, None
    assert trimmed == ORIGINS and len(seen) == 198


def mapping(report, times):
    assert [report[side+'_timing']['pts_us'] for side in ('left', 'right')] == times
    rows = [(i, j) for i, j, distance in report['pairs']]
    assert all(0 <= i < len(times[0]) and 0 <= j < len(times[1]) for i, j in rows)
    assert all(i < u and j < v for (i, j), (u, v) in zip(rows, rows[1:]))
    return set(rows)


def measure(args, chroma, root, paths, times, saved):
    """No source labels enter the CLI, FFmpeg or proposal selection."""
    result, raw = {}, None
    for order in (1, -1):
        files = paths[::order]
        pts = times[::order]
        fixed = saved
        locked = None
        if saved is None:
            # The new reference changes the content and compression history.
            # Its .13 map cannot be obtained by subtracting four from indices.
            cmd = [args.baseline, *chroma.FLAGS, '--guard-replays', '--guard-chroma', *files]
            base = json.loads(invoke(cmd, (0, 2)).stdout)
            fixed = mapping(base, pts)
            locked = set(map(tuple, base['pairs']))
        elif order == -1:
            fixed = {(j, i) for i, j in saved}
        maps = {'baseline': fixed}
        for mode in ('picture', 'clock'):
            clock = mode == 'clock'
            report = comparison(args.cli, files, False, clock)
            assert report['regional']['mode'] == ('shared_clock' if clock else 'picture')
            pairs = mapping(report, pts)
            if args.previous_regional:
                prior = comparison(args.previous_regional, files, False, clock)
                assert set(map(tuple, prior['pairs'])) <= set(map(tuple, report['pairs']))
            if locked is not None:
                assert locked <= set(map(tuple, report['pairs'])), (mode, 'changed baseline triple')
            added = pairs - fixed
            assert fixed <= pairs, (mode, 'lost baseline pair', sorted(fixed - pairs))
            declared = report['regional']['added']
            assert len(added) == len(declared) and added == set(map(tuple, declared))
            if added:
                if raw is None:
                    raw = [chroma.decode(path) for path in paths]
                    assert list(map(len, raw)) == list(map(len, times))
                with TemporaryDirectory(dir=root) as graph:
                    check_graph(args.ff, files, raw[::order], report, False, Path(graph), clock=clock)
            maps[mode] = pairs
        if order == 1:
            result = maps
        else:
            for mode, pairs in maps.items():
                assert result[mode] == {(j, i) for i, j in pairs}, (mode, 'input-order disagreement')
    return result


def trial(args, chroma, group, key, src, target, left, right, saved):
    scene, case, crf = key
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [root/'a.mkv', root/'b.mkv']
        times = []
        for path, pictures, q in zip(paths, (src, target), (22, crf), strict=True):
            _, ms = chroma.encode(path, pictures, q, Fraction(30000, 1001))
            times.append([t*1000 for t in ms])
        maps = measure(args, chroma, root, paths, times, saved)
    good, repeats = chroma.labels(left, right)
    counts = Counter(cases=1, eligible=len(good))
    failures = {}
    for mode, pairs in maps.items():
        # Baseline counts describe its entire map. Mode counts describe only
        # additions, so a previously wrong position cannot mask a new one.
        rows = pairs if mode == 'baseline' else pairs - maps['baseline']
        wrong = rows - good - repeats
        edited = {(i, j) for i, j in wrong if right[j] is None}
        counts[mode+'_correct'] += len(rows & good)
        counts[mode+'_repeat'] += len(rows & repeats)
        counts[mode+'_altered'] += len(edited)
        counts[mode+'_wrong_time'] += len(wrong - edited)
        if mode != 'baseline':
            counts[mode+'_graph_checks'] += 2 if rows else 0
            if rows - good:
                failures[mode] = sorted(rows - good)
    return dict(group=group, scene=scene, case=case, crf=crf, counts=counts, ineligible_additions=failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('bridge', 'baseline', 'cli', 'ff', 'report'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--group', choices=('original', 'same-origin', 'all'), default='all')
    parser.add_argument('--only', nargs=3, metavar=('SCENE', 'CASE', 'CRF'),
                        help='Filter by case, e.g. quiet mix5 28. Use --group to select one origin.')
    parser.add_argument('--previous-regional', type=lambda p: Path(p).resolve(strict=True),
                        help='Also require all positions and distances from this earlier regional CLI')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    if not invoke([args.baseline, '--version']).stdout.decode().strip().endswith('bridge.13'):
        parser.error('Use the original bridge.13 executable for the baseline')
    sys.path.insert(0, str(args.bridge))
    import test_chroma_guard as chroma
    totals = {}
    failed = 0
    for group, key, *item in controls(chroma, args.report):
        if args.group not in ('all', group) or (args.only and list(map(str, key)) != args.only):
            continue
        try:
            row = trial(args, chroma, group, key, *item)
        except Exception:
            print('Failed', group, *key, file=sys.stderr, flush=True)
            raise
        totals.setdefault(group, Counter()).update(row['counts'])
        failed += bool(row['ineligible_additions'])
        print(json.dumps(row, sort_keys=True), flush=True)
    if not totals:
        parser.error('No generated controls selected')
    if not args.only:
        for group, n in [('original', 198), ('same-origin', 72)]:
            if args.group in ('all', group):
                assert totals[group]['cases'] == n
    print(json.dumps(dict(totals=totals, failed_cases=failed), sort_keys=True), flush=True)
    if failed:
        raise SystemExit(f'Comparisons with new mixed, wrong-time or repeated positions: {failed}')


if __name__ == '__main__':
    main()
