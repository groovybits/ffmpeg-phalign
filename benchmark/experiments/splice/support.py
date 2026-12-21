# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exploratory test on Bus and Crew. Pool detail counts before fitting the same model."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit import bench, ensure, m, cases as bus_cases
from challenge import cases, direction
from review import evaluate


def vote(test):
    if test['ppm'] is None:
        return 'abstain'
    result = direction(test)
    if result == 'none' and all(same > max(5000, 2*abs(cross), 2*abs(lost))
                                for same,cross,lost in test['ppm']):
        return 'intact'
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--challenge', type=Path, help='Crew paired audit')
    group.add_argument('--audit', type=Path, help='Bus paired audit')
    ap.add_argument('--cache', type=Path)
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    data = args.challenge or args.audit
    label, specs = ('crew', cases()) if args.challenge else ('bus', bus_cases())
    report = json.loads(data.read_text())
    ensure(report['scope'] == 'CLI and FFmpeg in both orders', 'Missing paired audit')
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        source = m.source(bench.BY_ID[label], args.cache, root, args.offline, floor).resolve()
        for spec,row in zip(specs, report['cases'], strict=True):
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as td:
                checks = evaluate(Path(td), source, spec, row, pooled=True)['tested']
            for test in checks:
                test['vote'] = vote(test)
            flags = {tuple(t['pair']) for t in checks if t['vote'] not in ('abstain','none')}
            wrong = set(map(tuple, row['existing_other']))
            result = dict(name=row['name'], candidates=checks, lost=sorted(flags-wrong),
                          flagged_errors=sorted(flags&wrong), remaining=sorted(wrong-flags))
            rows.append(result)
            print(json.dumps(result, separators=(',',':')), flush=True)
    bench.put(args.out, dict(input_sha256=m.sha(data), cases=rows))


if __name__ == '__main__':
    main()
