# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check initial-pair removals against the prior regional matcher and decoded graphs.

Run the Rust CLI in both input orders with each build's own FFmpeg. Use the
candidate FFmpeg graph in each order as a second implementation path. Score
one direction only. Generated truth is kept out of the matchers.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cadence_cases
import cadence_verify as cv
import retained_blind
import retained_confirm
import retained_mixed
import skipped_probe
from regional_verify import check_graph, comparison

GROUPS = dict(cadence=16, mixed=28, chips=20, blind=12, confirm=20, fresh=24)


def fixtures(group):
    if group == 'chips':
        digest = sha256()
        for spec, video, audio in skipped_probe.new_inputs():
            digest.update(json.dumps(spec, sort_keys=True).encode())
            for arr in (*video, *audio):
                digest.update(arr.tobytes())
        lock = digest.hexdigest()
        record = Path(skipped_probe.__file__).with_name('skipped-results.json')
        assert lock == json.loads(record.read_text())['fresh_sha256']
        return lock, skipped_probe.new_inputs
    if group == 'fresh':
        import initial_blind as inputs
    else:
        inputs = dict(cadence=cadence_cases, mixed=retained_mixed,
                      blind=retained_blind, confirm=retained_confirm)[group]
    return inputs.verify(), inputs.cases


def read_map(cli, ff, paths, pts, assisted, clock):
    os.environ['FRAMEALIGN_FFMPEG'] = str(ff)
    data = comparison(cli, paths, assisted, clock)
    triples = cv.pairs(data, pts)
    added = set(map(tuple, data['regional']['added']))
    assert len(added) == len(data['regional']['added'])
    assert added <= {row[:2] for row in triples}
    return triples, added, data


def trial(args, folder, spec, video, audio):
    from test_replays import decode

    pts = spec['pts_ms']
    paths = [cv.encode(folder, *row)
             for row in zip('ab', video, audio, pts, spec['crf'], strict=True)]
    raw = [decode(path) for path in paths]
    assert list(map(len, raw)) == list(map(len, video))
    scores, removed = {}, {}
    locked = None
    for mode in cv.MODES:
        assisted, clock = mode == 'assisted', mode == 'clock'
        for step in (1, -1):
            files, times = paths[::step], pts[::step]
            prior, extra, _ = read_map(args.base_cli, args.base_ff, files, times, assisted, clock)
            candidate, added, data = read_map(args.cli, args.ff, files, times, assisted, clock)
            withheld = list(map(tuple, data['regional']['initial_withheld']))
            assert sorted(r[:2] for r in prior - candidate) == withheld
            assert {(i, j, bits) for i, j, bits, why in data['possible_mixtures']
                    if why == 'regional_motion'} == prior - candidate
            for i, j in withheld:
                assert [i, 'possible_mix'] in data['left_gaps']
                assert [j, 'possible_mix'] in data['right_gaps']
                for field in ('resolved_left', 'temporal_left', 'sadd_left',
                              'context_recovered_left', 'texture_recovered_left'):
                    assert i not in data.get(field, [])
            assert candidate <= prior, 'new pair or changed distance'
            assert added == extra, 'regional additions changed'
            check_graph(args.ff, files, raw[::step], data, assisted, folder, clock=clock)
            if step == 1:
                forward = prior, candidate, extra
            else:
                assert forward == ({(j, i, d) for i, j, d in prior},
                                   {(j, i, d) for i, j, d in candidate},
                                   {(j, i) for i, j in extra}), 'reverse order differs'
        before, after, recovery = forward
        initial = {row for row in before if row[:2] not in recovery}
        if locked is None:
            locked = initial
        assert locked == initial, 'prior first-pass map differs by mode'
        assert before - after <= initial, 'removed a regional addition'
        removed[mode] = sorted(row[:2] for row in before - after)
        groups = dict(prior=[r[:2] for r in before], locked=[r[:2] for r in initial],
                      removed=removed[mode], candidate=[r[:2] for r in after], recovery=recovery)
        scores[mode] = {key: cv.classify(rows, spec) for key, rows in groups.items()}
    return dict(scene=spec['scene'], case=spec['case'], eligible=len(spec['gold']),
                authored=len(spec['ids']), scores=scores, removed=removed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('core', 'bridge', 'base_cli', 'base_ff', 'cli', 'ff'):
        parser.add_argument(field, type=lambda path: Path(path).resolve(strict=True))
    parser.add_argument('--group', choices=GROUPS, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    sys.path.insert(0, str(args.bridge))
    lock, cases = fixtures(args.group)
    scores = {mode: {} for mode in cv.MODES}
    result = dict(group=args.group, fixture=lock, scores=scores, eligible=0,
                  authored=0, cases=0, breakdown=[])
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
    result['graphs'] = result['cases'] * 2 * len(cv.MODES)
    if args.group == 'cadence':
        assert result['eligible'] == 1040
        for mode in cv.MODES:
            assert scores[mode]['locked'] == dict(accepted=695, correct=486, modified=201,
                                                  ambiguous=8, wrong_time=0)
    print(json.dumps(result, sort_keys=True, indent=2))
    if any(row['removed']['correct'] for row in scores.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
