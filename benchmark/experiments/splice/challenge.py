# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test a second direction on Bus and freeze both decisions for two Crew windows."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit import audit, bench, ensure, m
from review import evaluate


def cases():
    for h, start, kernel, dose in ((480, 144, None, 4), (576, 240, 'lanczos', 8)):
        yield 'crew', h, 'clean', start, kernel
        for pos, offset in [(20,6), (26,-6), (20,1), (26,-1), (20,-1), (26,1)]:
            yield 'crew', h, f'single.{pos}.{offset}.{dose}', start, kernel


def direction(test):
    # The first review tested across the splice. Apply the same minimum and
    # dominance test to the deleted neighbor, without combining their votes.
    if test['flag']:
        return 'across'
    if all(lost > max(5000, 2*abs(same), 2*abs(cross)) for same,cross,lost in test['ppm']):
        return 'deleted'
    return 'none'


def summary(rows, checks):
    totals = dict(eligible=0, correct=0, missed=0, wrong=0, reviewed_clean=0,
                  reviewed_wrong=0, across=0, deleted=0, lost=0, remaining=0)
    for row, check in zip(rows, checks, strict=True):
        ensure(row['name'] == check['name'], 'Mismatched case')
        other = row['existing_other']
        totals['eligible'] += row['eligible']
        totals['correct'] += row['correct']
        totals['missed'] += row['eligible']-row['correct']
        totals['wrong'] += len(other)
        for test in check['tested']:
            ensure(test['pair'] in row['accepted'], 'Unaccepted coordinate')
            wrong = test['pair'] in other
            totals['reviewed_wrong' if wrong else 'reviewed_clean'] += 1
            vote = direction(test)
            if vote != 'none':
                totals[vote if wrong else 'lost'] += 1
    totals['remaining'] = totals['wrong'] - totals['across'] - totals['deleted']
    return totals


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build', nargs=2, type=Path, required=True, metavar=('CLI','FFMPEG'))
    ap.add_argument('--cache', type=Path)
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    build = [f.resolve(strict=True) for f in args.build]
    rows, checks = [], []
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        source = m.source(bench.BY_ID['crew'], args.cache, root, args.offline, floor).resolve()
        for spec in cases():
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as td:
                row = audit(Path(td), build, source, spec)
            with TemporaryDirectory(dir=root) as td:
                check = evaluate(Path(td), source, spec, row)
            rows.append(row)
            checks.append(check)
            print(row['name'], json.dumps(summary([row],[check])), flush=True)
    bench.put(args.out, dict(scope='CLI and FFmpeg in both orders', cases=rows,
                              review=checks, summary=summary(rows, checks)))


if __name__ == '__main__':
    main()
