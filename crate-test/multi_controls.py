# SPDX-License-Identifier: LGPL-2.1-or-later
"""Restore one blend before encoding. Test the reviewer and actual output separately."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import cadence_verify as cv
import initial_controls
from multi_verify import fixtures, read_map, exclusions
from regional_verify import check_graph
from retained_verify import all_positions


def restores(args, part):
    from test_replays import decode
    totals = Counter()
    digest, cases = fixtures(args.group)
    for index, (spec, video, audio) in enumerate(cases()):
        if not spec['altered'] or (index // 2) % args.jobs != part:
            continue
        pts = spec['pts_ms']
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = [cv.encode(root, *row) for row in
                     zip('ab', video, audio, pts, spec['crf'], strict=True)]
            ref, before = map(decode, files)

            def trial(paths):
                old, extra, prior = read_map(args.base_cli, args.base_ff, paths, pts, True, False, False)
                new, kept, result = read_map(args.cli, args.ff, paths, pts, True, False, False)
                assert new <= old and kept == extra
                earlier, current = exclusions(prior, old), exclusions(result, new)
                assert earlier <= current and current - earlier == old - new
                return {p[:2] for p in old}, {p[:2] for p in new}, extra, result

            previous, retained, added, _ = trial(files)
            changes = previous - retained
            targets = {(i, j) for i, j in previous - added if j in spec['altered']}
            assert changes <= targets
            if args.group != 'fresh':
                targets = changes
            for i, j in sorted(targets):
                assert spec['ids'][j] == i
                right = video[1].copy()
                right[j] = video[0][i]
                truth = dict(spec, altered=[v for v in spec['altered'] if v != j],
                             gold=spec['gold'] + [(i, j)])
                with TemporaryDirectory(dir=root) as td:
                    folder = Path(td)
                    path = cv.encode(folder, 'restore', right, audio[1], pts[1], spec['crf'][1])
                    raw = [ref, decode(path)]
                    assert len(raw[1]) == len(right)
                    totals.update(restored=1, decoded_changed=int(raw[1][j] != before[j]))
                    if args.group == 'fresh':
                        # Force the complete monotone authored path, even where both
                        # matchers abstain. The real graphs never receive this path.
                        flags, forced = all_positions(args.driver, folder, raw, truth, set())
                        totals.update(forced_correct_flags=forced['correct'],
                                      forced_targets=int((i, j) in flags))
                    if (i, j) in changes:
                        old, new, _, data = trial([files[0], path])
                        check_graph(args.ff, [files[0], path], raw, data, True, folder)
                        gold = set(truth['gold'])
                        totals.update(graphs=1, prior_target=int((i, j) in old),
                                      candidate_target=int((i, j) in new),
                                      prior_correct=len(old & gold), candidate_correct=len(new & gold),
                                      lost_correct=len((old - new) & gold))
                if totals['restored'] % 25 == 0:
                    print(args.group, totals['restored'], file=sys.stderr, flush=True)
    return digest, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('core', 'bridge', 'base_cli', 'base_ff', 'cli', 'ff'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--group', choices=('clean', 'fresh', 'mixed', 'novel'), required=True)
    parser.add_argument('--jobs', type=int, choices=range(1, 7), default=1,
                        help='Split restoration cases among independent local processes')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    sys.path.insert(0, str(args.bridge))
    with TemporaryDirectory() as td:
        root = Path(td)
        shutil.copy(Path(__file__).with_name('multi_all.rs'), root)
        shutil.copy(args.core/'regional/multi.rs', root)
        subprocess.run(['rustc', '--edition=2021', '-O', 'multi_all.rs'],
                       cwd=root, check=True, timeout=90)
        args.driver = root/'multi_all'
        if args.group == 'clean':
            result = dict(group='clean', fixture=fixtures('cadence')[0],
                          totals=initial_controls.clean(args))
        else:
            if args.jobs == 1:
                parts = [restores(args, 0)]
            else:
                with ProcessPoolExecutor(args.jobs) as pool:
                    parts = list(pool.map(restores, [args] * args.jobs, range(args.jobs)))
            totals = Counter()
            for digest, counts in parts:
                assert digest == parts[0][0]
                totals.update(counts)
            if args.group == 'fresh':
                assert totals['restored'] == 644
            result = dict(group=args.group, fixture=parts[0][0], totals=totals)
    print(json.dumps(result, indent=2, sort_keys=True))
    if any(result['totals'][k] for k in ('lost_correct', 'forced_correct_flags',
                                         'forced_targets', 'flagged')):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
