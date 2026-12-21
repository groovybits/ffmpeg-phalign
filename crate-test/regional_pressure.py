# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare two opt-in regional builds on weak temporal mixtures.

Run from crate-test with the filter test directory and two CLI/FFmpeg pairs.
The default arm is assisted. Add --all-modes for picture and shared clock.
--smoke runs four distinct conditions with filter checks even on unchanged maps.
The full matrix checks both graphs for each changed mode in both input orders.
Existing errors are reported separately. Only newly accepted positions are
subject to the eligibility gate. Every prior triple must remain unchanged.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import beta_cases
from beta_eval import encode, score
from regional_verify import check_graph, comparison


SMOKE = {
    ('half_rate', 5, -1, 33, 12, 76),
    ('half_rate', 15, 1, 33, 46, 58),
    ('joint', 10, -1, 33, 25, 31),
    ('two_cuts', 5, 1, 33, 12, 76),
}


def plan(smoke, isolated=False):
    if isolated:
        return {('joint', pct, side, crf, 29, 30): ['edge18']
                for pct, side, crf in product((5, 10, 15), (-1, 1), (29, 33, 37))}
    # Bounds are half-open source ticks, even for a sparse delivered stream.
    rows = {}
    for group, grid in (
        ('matrix48', product(('joint', 'two_cuts', 'intact', 'half_rate'),
                             (5, 15, 25), (-1, 1), (33,), ((12, 76), (46, 58)))),
        ('burst72', product(('joint', 'two_cuts'), (5, 10), (1, -1),
                            (29, 33, 37), ((46, 59), (25, 31), (12, 76)))),
    ):
        for case, percent, side, crf, (lo, hi) in grid:
            key = case, percent, side, crf, lo, hi
            rows.setdefault(key, []).append(group)
    assert Counter(name for names in rows.values() for name in names) == dict(matrix48=48, burst72=72)
    assert len(rows) == 116 and SMOKE <= rows.keys()
    return {k: v for k, v in rows.items() if not smoke or k in SMOKE}


def fixture(base, video, key):
    case, percent, side, crf, lo, hi = key
    assert case == base['case'] and not base['altered']
    ids = base['video_ids']
    changed = [j for j, i in enumerate(ids) if lo <= i < hi]
    other = [ids[j] + side for j in changed]
    assert changed and all(0 <= i < len(video[0]) for i in other)
    edited = video[1].copy()
    before = edited[changed].astype('i4')
    neighbor = video[0][other].astype('i4')
    edited[changed] = (before*(100-percent) + neighbor*percent + 50)//100
    # Check uniqueness and labels against the uncompressed source itself.
    source = {bytes(row): i for i, row in enumerate(video[0])}
    assert len(source) == len(video[0])
    assert [source.get(bytes(row)) for row in edited] == [
        None if j in changed else i for j, i in enumerate(ids)]
    spec = dict(base, altered=changed, crf=[base['crf'][0], crf])
    return spec, edited


def validate(report, pts):
    for side, expected in zip(('left', 'right'), pts, strict=True):
        assert report[side+'_timing']['pts_us'] == expected
    triples = set(map(tuple, report['pairs']))
    positions = {row[:2] for row in triples}
    assert len(positions) == len(report['pairs'])
    assert all(0 <= i < len(pts[0]) and 0 <= j < len(pts[1]) for i, j in positions)
    recovered = set(map(tuple, report['regional']['added']))
    assert len(recovered) == len(report['regional']['added']) and recovered <= positions
    return triples, recovered


def measure(builds, paths, pts, mode):
    reports = {}
    forward = []
    for label, (cli, ff) in builds.items():
        os.environ['FRAMEALIGN_FFMPEG'] = str(ff)
        for step in (1, -1):
            data = comparison(cli, paths[::step], mode == 'assisted', mode == 'clock')
            triples, recovered = validate(data, pts[::step])
            reports[label, step] = data
            if step == 1:
                forward.append((triples, recovered))
            else:
                assert {(j, i, d) for i, j, d in triples} == forward[-1][0], 'reverse pairs or distances'
                assert {(j, i) for i, j in recovered} == forward[-1][1], 'reverse recovery'
    (old, prior), (new, revised) = forward
    assert old <= new, 'a prior pair was removed or its distance changed'
    old_pos = {row[:2] for row in old}
    new_pos = {row[:2] for row in new}
    assert old_pos-prior == new_pos-revised, 'pre-regional map changed'
    gained = new_pos-old_pos
    assert prior <= revised and gained == revised-prior
    return reports, dict(original=old_pos-prior, prior_recovery=prior, prior_total=old_pos,
                         gained=gained, candidate_total=new_pos)


def classify(spec, pairs):
    counts = score(spec, pairs)
    del counts['eligible'], counts['missed']
    return dict(counts, accepted=len(pairs), errors=len(pairs)-counts['correct'])


def trial(args, builds, spec, key, paths, out, modes):
    from test_replays import decode

    lengths = [beta_cases.COUNT, len(spec['video_ids'])]
    pts = [[round(i*1000/fps)*1000 for i in range(n)]
           for n, fps in zip(lengths, spec['fps'], strict=True)]
    raw = None
    results = {}
    for mode in modes:
        reports, maps = measure(builds, paths, pts, mode)
        checks = 0
        if args.smoke or args.all_graphs or maps['gained']:
            if raw is None:
                raw = [decode(p) for p in paths]
                assert list(map(len, raw)) == lengths
            for (label, step), data in reports.items():
                check_graph(builds[label][1], paths[::step], raw[::step], data,
                            mode == 'assisted', out, clock=mode == 'clock')
                checks += 1
        scored = {name: classify(spec, positions) for name, positions in maps.items()}
        bad = scored['gained']['errors']
        if bad:
            print('New ineligible pairs', mode, key, bad, file=sys.stderr)
        scored['coverage'] = dict(comparisons=1, eligible=len(beta_cases.eligible(spec)),
                                  comparisons_with_gains=int(bool(maps['gained'])),
                                  regressions=int(bad > 0), graph_checks=checks)
        results[mode] = scored
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bridge', 'base_cli', 'base_ff', 'candidate_cli', 'candidate_ff'):
        parser.add_argument(name, type=lambda p: Path(p).resolve(strict=True))
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument('--smoke', action='store_true')
    subset.add_argument('--isolated', action='store_true',
                        help='Only mix the last picture before a cut with one neighbor')
    parser.add_argument('--all-modes', action='store_true')
    parser.add_argument('--all-graphs', action='store_true', help='Check unchanged modes too')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    sys.path.insert(0, str(args.bridge))
    builds = dict(baseline=(args.base_cli, args.base_ff),
                  candidate=(args.candidate_cli, args.candidate_ff))
    modes = ['assisted', 'picture', 'clock'] if args.all_modes else ['assisted']
    digests = {name: dict(cli=sha256(cli.read_bytes()).hexdigest(), ffmpeg=sha256(ff.read_bytes()).hexdigest())
               for name, (cli, ff) in builds.items()}
    rows = plan(args.smoke, args.isolated)
    lock = beta_cases.verify()
    totals = {name: {mode: {} for mode in modes} for name in (('edge18', 'distinct') if args.isolated else ('matrix48', 'burst72', 'distinct'))}
    done = set()
    for base, video, pcm in beta_cases.cases():
        if base['scene'] != 'beacon':
            continue
        conditions = [key for key in rows if key[0] == base['case']]
        if not conditions:
            continue
        with TemporaryDirectory() as folder:
            root = Path(folder)
            a = encode(root, 'a', video[0], pcm[0], base['crf'][0], base['fps'][0])
            for key in conditions:
                assert key not in done
                spec, edited = fixture(base, video, key)
                with TemporaryDirectory(dir=root) as tmp:
                    out = Path(tmp)
                    b = encode(out, 'b', edited, pcm[1], spec['crf'][1], spec['fps'][1])
                    result = trial(args, builds, spec, key, [a, b], out, modes)
                for group in (*rows[key], 'distinct'):
                    for mode, scores in result.items():
                        for label, counts in scores.items():
                            totals[group][mode].setdefault(label, Counter()).update(counts)
                done.add(key)
                if len(done) % 10 == 0 or len(done) == len(rows):
                    print('Checked', len(done), 'of', len(rows), 'distinct inputs', file=sys.stderr, flush=True)
    assert done == rows.keys()
    passed = all(row['gained']['errors'] == 0 for row in totals['distinct'].values())
    report = dict(smoke=args.smoke, beta_sha256=lock, binary_sha256=digests, groups=totals,
                  distinct_cases=len(done), clean_gains=passed)
    print(json.dumps(report, indent=2, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
