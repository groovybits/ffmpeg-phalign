# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify the v44 blend screen against every accepted v43 coordinate."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import candidate
from audit import (ROOT, bench, checked_pairs, classify, count, ensure, expected, m,
                   read, validate_trace, validate_truth)
from verify import read_lines


def unpack(row, record):
    """v43 and v44 both use v42 as the compression base, as in candidate.collect."""
    trace = dict(record.get('trace', row['v42']), cpu_us=record['cpu_us'])
    name = row['source'] + '.' + row['case']
    ensure(candidate.fingerprint(trace) == record['sha256'], name + ' trace mismatch')
    pairs = checked_pairs(row, trace['pairs'])
    validate_trace(trace, pairs)
    return trace, pairs


def compare(row, old, new):
    name = row['source'] + '.' + row['case']
    unique = validate_truth(row)
    before, prior = unpack(row, old)
    after, pairs = unpack(row, new)
    removed = prior - pairs
    mixed = classify(row, prior)['mixed_accepted']
    ensure(not pairs - prior, name + ' added a coordinate')
    ensure(not removed & unique, name + ' lost a correct pair')
    ensure(removed <= mixed, name + ' withheld a non-blend')
    # A deletion can change the next step or start a new run. Retained pairs
    # must keep their own distances, even when their output positions change.
    kept = [d for p, d in zip(before['pairs'], before['distance']) if tuple(p) in pairs]
    ensure(kept == after['distance'], name + ' distance changed')
    if not removed:
        ensure(old['sha256'] == new['sha256'], name + ' unexplained trace change')
    stats = count(row, pairs)
    stats.update(blends_before=len(mixed), withheld=len(removed), lost=len(removed & unique),
                 cli_us=sum(t[0] for t in new['cpu_us']), graph_us=sum(t[1] for t in new['cpu_us']))
    return stats


def verify(rows, baseline, runs):
    totals = defaultdict(Counter)
    ensure(len(rows) == len(baseline) == len(runs) == 397, 'Incomplete replay')
    ensure(runs.keys() == baseline.keys(), 'Cases changed')
    for row in rows:
        name = row['source'] + '.' + row['case']
        stats = compare(row, baseline[name], runs[name])
        split = row['split']
        for group in (split, split + '/' + row['track'], 'source/' + row['source'],
                      split + '/recipe/' + row['case']):
            totals[group].update(stats)
    return dict(totals)


def collect(root, rows):
    # candidate.collect verifies each case's inputs, map, clocks, distances,
    # steps and both decoded output pins in both orders before compression.
    for folder, _, _, _ in expected():
        files = read(root / folder / 'run.json')['files']
        for filename in ('bench.py', 'compare.py', 'fields.py', 'media.py', 'score.py', 'sources.json'):
            ensure(files[filename] == m.sha(ROOT / filename), 'Benchmark changed ' + filename)
    return candidate.collect(root, rows)


def report(totals):
    for split in ('evaluation', 'development'):
        stats = totals[split]
        precision = f"{stats['correct'] / stats['accepted']:.2%}" if stats['accepted'] else 'n/a'
        print(split, 'precision', precision, dict(stats))
    for group, stats in sorted(totals.items()):
        if group.startswith('source/'):
            print(group, 'withheld', stats['withheld'], 'of', stats['blends_before'],
                  'remaining', stats['mixed_accepted'], 'lost', stats['lost'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, help='Check a complete local replay against the saved traces')
    parser.add_argument('--save', action='store_true', help='Create v44.json from a verified replay')
    args = parser.parse_args()
    if args.save and not args.run:
        parser.error('--save requires --run')
    maps, prior, path = (HERE / name for name in ('maps.jsonl', 'v43.json', 'v44.json'))
    ensure(m.sha(maps) == read(HERE / 'summary.json')['sha256'], 'Baseline ledger changed')
    rows = read_lines(maps)
    old = read(prior)
    baseline = old['cases']
    ensure(candidate.verify(rows, baseline) == old['totals'], 'v43 totals changed')
    digest = m.sha(prior)
    if args.run:
        actual = collect(args.run, rows)
        actual['v43_sha256'] = digest
        actual['totals'] = verify(rows, baseline, actual['cases'])
        if args.save:
            bench.put(path, actual)
        elif not path.exists():
            print('Local replay only. No v44.json to compare.')
            report(actual['totals'])
            return
    saved = read(path)
    ensure(saved['v43_sha256'] == digest, 'Wrong v43 baseline')
    totals = verify(rows, baseline, saved['cases'])
    ensure(totals == saved['totals'], 'v44 totals changed')
    if args.run:
        # The executable digest and CPU cost can differ on a fresh build.
        for name, case in actual['cases'].items():
            ensure(case['sha256'] == saved['cases'][name]['sha256'], name + ' trace changed')
        print('All 397 local traces matched the saved replay in both orders.')
    report(totals)


if __name__ == '__main__':
    main()
