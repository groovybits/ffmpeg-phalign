# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare two builds that both screen initial pairs for temporal mixtures.

The candidate graph is verified against its CLI in both orders, in all three
modes. Enable --baseline-graphs to check the baseline graph as well. Counts
score each forward comparison once. Fixtures are generated locally.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cadence_verify as cv
import initial_verify as previous
from regional_verify import comparison, check_graph


GROUPS = dict(previous.GROUPS, novel=32, pressure=18)


def fixtures(group):
    if group in previous.GROUPS:
        return previous.fixtures(group)
    if group == 'novel':
        import multi_blind as inputs
    elif group == 'pressure':
        import multi_clean as inputs
    else:
        raise ValueError(group)
    return inputs.verify(), inputs.cases


def read_map(cli, ff, paths, pts, assisted, clock, file_mode):
    if not file_mode:
        return previous.read_map(cli, ff, paths, pts, assisted, clock)
    os.environ['FRAMEALIGN_FFMPEG'] = str(ff)
    data = comparison(cli, paths, assisted, clock, file_mode=True)
    triples = cv.pairs(data, pts)
    extra = set(map(tuple, data['regional']['added']))
    assert len(extra) == len(data['regional']['added'])
    assert extra <= {row[:2] for row in triples}
    return triples, extra, data


def exclusions(data, triples):
    # Distances on previously excluded pairs are part of the evidence too.
    rows = [(i, j, d) for i, j, d, why in data['possible_mixtures']
            if why == 'regional_motion']
    pairs = list(map(tuple, data['regional']['initial_withheld']))
    assert sorted(row[:2] for row in rows) == pairs
    assert len(pairs) == len(set(pairs))
    assert not set(pairs).intersection(row[:2] for row in triples)
    for i, j in pairs:
        assert [i, 'possible_mix'] in data['left_gaps']
        assert [j, 'possible_mix'] in data['right_gaps']
        for field in ('resolved_left', 'temporal_left', 'sadd_left',
                      'context_recovered_left', 'texture_recovered_left'):
            assert i not in data.get(field, [])
    return set(rows)


def trial(args, folder, spec, video, audio):
    from test_replays import decode
    pts = spec['pts_ms']
    paths = [cv.encode(folder, *row) for row in
             zip('ab', video, audio, pts, spec['crf'], strict=True)]
    raw = [decode(path) for path in paths]
    assert list(map(len, raw)) == list(map(len, video))
    scores, removed = {}, {}
    locked = None
    for mode in cv.MODES:
        assisted, clock = mode == 'assisted', mode == 'clock'
        for step in (1, -1):
            files, times = paths[::step], pts[::step]
            states = []
            for cli, ff, graph in ((args.base_cli, args.base_ff, args.baseline_graphs),
                                   (args.cli, args.ff, True)):
                triples, added, data = read_map(cli, ff, files, times, assisted, clock,
                                                args.file_recovery)
                withheld = exclusions(data, triples)
                if graph:
                    with TemporaryDirectory(dir=folder) as out:
                        check_graph(ff, files, raw[::step], data, assisted, Path(out),
                                    file_mode=args.file_recovery, clock=clock)
                states.append((triples, added, withheld))
            (prior, extra, old), (candidate, added, new) = states
            assert candidate <= prior, 'new pair or changed distance'
            assert extra == added, 'regional additions changed'
            assert old <= new, 'previous exclusion or its distance changed'
            assert new - old == prior - candidate, 'map delta differs from new exclusions'
            if step == 1:
                forward = states
            else:
                for (pairs, additions, withheld), expected in zip(states, forward, strict=True):
                    assert expected == ({(j, i, d) for i, j, d in pairs},
                                        {(j, i) for i, j in additions},
                                        {(j, i, d) for i, j, d in withheld}), 'reverse order differs'
        (before, recovery, earlier), (after, _, current) = forward
        initial = {row for row in before if row[:2] not in recovery}
        if locked is None:
            locked = initial, earlier, current
        assert locked == (initial, earlier, current), 'initial review differs by mode'
        assert before - after <= initial, 'removed a recovery addition'
        removed[mode] = sorted(row[:2] for row in before - after)
        groups = dict(prior=before, locked=initial, candidate=after, removed=before-after,
                      recovery=recovery, prior_withheld=earlier, candidate_withheld=current)
        scores[mode] = {name: cv.classify([r[:2] for r in rows], spec)
                        for name, rows in groups.items()}
    return dict(scene=spec['scene'], case=spec['case'], eligible=len(spec['gold']),
                authored=len(spec['ids']), scores=scores, removed=removed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('core', 'bridge', 'base_cli', 'base_ff', 'cli', 'ff'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--group', choices=GROUPS, required=True)
    parser.add_argument('--file-recovery', action='store_true',
                        help='Enable conditional file recovery in both builds')
    parser.add_argument('--baseline-graphs', action='store_true',
                        help='Also run graph checks for the baseline')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    sys.path.insert(0, str(args.bridge))
    lock, cases = fixtures(args.group)
    scores = {mode: {} for mode in cv.MODES}
    result = dict(group=args.group, fixture=lock, scores=scores, eligible=0,
                  authored=0, cases=0, breakdown=[], file_recovery=args.file_recovery)
    for spec, video, audio in cases():
        with TemporaryDirectory() as tmp:
            case = trial(args, Path(tmp), spec, video, audio)
        result['breakdown'].append(case)
        result['cases'] += 1
        for field in ('eligible', 'authored'):
            result[field] += case[field]
        for mode, rows in case['scores'].items():
            for name, counts in rows.items():
                scores[mode].setdefault(name, Counter()).update(counts)
        print(args.group, result['cases'], file=sys.stderr, flush=True)
    assert result['cases'] == GROUPS[args.group]
    result['candidate_graphs'] = result['cases'] * 2 * len(cv.MODES)
    result['baseline_graphs'] = result['candidate_graphs'] if args.baseline_graphs else 0
    result['graphs'] = result['candidate_graphs'] + result['baseline_graphs']
    print(json.dumps(result, sort_keys=True, indent=2))
    if any(row['removed']['correct'] for row in scores.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
