# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit a native Beta 4 candidate against the fixed Beta 3 release maps."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'beta3'))
import field_check as fc
from release_progress import SCOPE, scope
from audit import delta, ensure, read, m

SAVED = HERE / 'audit-both.json'
PINS = {SCOPE: '9e8416512500aeca1afc578e7d40e3f1a84d8ed33d222ad64ec352eeddde6ba0',
        fc.SAVED: '097a42948a1aac594132e4f9366d3014a4832521df3f6715e50ee18a4d559c95'}


def inputs():
    for path, digest in PINS.items():
        ensure(m.sha(path) == digest, 'Changed ' + path.name)
    rows = fc.fixtures()
    ensure(scope(rows) == read(SCOPE), 'Changed comparison inputs or eligibility')
    return rows, read(fc.SAVED)


def verify(rows, old, result):
    """Reconstruct the saved traces, test coordinates, then recompute every rollup."""
    ensure(rows.keys() == old['cases'].keys() == result['cases'].keys() and len(rows) == 386,
           'Incomplete fixed set')
    totals = defaultdict(Counter)
    changes = {}
    for name, r in rows.items():
        good = fc.validate_truth(r)
        target = {j for _, j in good}
        prior, baseline = fc.unpack(r, old['cases'][name])
        trace, pairs = fc.unpack(r, result['cases'][name])
        ensure(baseline <= good, 'Baseline mismatch at ' + name)
        ensure(not (baseline - pairs), 'Lost correct coordinate at ' + name)
        ensure(pairs <= good, 'Incorrect coordinate at ' + name)
        if pairs == baseline:
            ensure(trace['pins'] == prior['pins'], 'Changed output pixels at ' + name)
        d = delta(good, baseline, pairs)
        if any(d.values()):
            changes[name] = d
        stats = fc.count(r, pairs)
        before = fc.count(r, baseline)
        wrong = sum(j in target for _, j in pairs-good)
        extra = sum(j not in target for _, j in pairs-good)
        entry = dict(cases=1, eligible=len(good), prior=len(baseline), correct=stats['correct'],
                     gained=len(d['gained']), lost=len(d['lost']), wrong=wrong, extra=extra,
                     missed=stats['missed'], unanswered=stats['missed']-wrong,
                     empty_before=before['empty'], empty=stats['empty'], complete=stats['perfect'],
                     target_cases=stats['targets'])
        groups = ['all', 'source/'+r['source'], 'recipe/'+r['case'], 'group/'+fc.category(r['case'])]
        if r['source'] in ('container', 'landscape-quiet'):
            groups.append('two-quiet')
        for k in groups:
            totals[r['split']+'/'+k].update(entry)
    ensure(json.loads(json.dumps(changes)) == result['changes'], 'Changed coordinate deltas')
    ensure(dict(totals) == result['totals'], 'Changed summary totals')
    return totals


def compare_run(rows, saved, run):
    # collect checks both orders, clocks, scores and reversed output digests.
    # The replay checks each CLI/filter invocation and each output frame.
    replay = fc.collect(run, rows)
    for n, current in replay['cases'].items():
        ensure(current['sha256'] == saved['cases'][n]['sha256'], 'Trace mismatch at ' + n)
    return replay['environment']['matchers'] == saved['environment']['matchers']


def markdown(totals, core, adapter):
    parts = ['# Beta 4 research · Native picture recovery', '']
    if core and adapter:
        for rev in (core, adapter):
            ensure(re.fullmatch('[0-9a-f]{40}', rev), 'Expected a full source revision')
        parts.extend([f'[FrameAlign](https://github.com/groovybits/framealign/tree/{core}) · '
                      f'[FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/{adapter})', ''])
    ev = totals['evaluation/all']
    quiet = totals['evaluation/two-quiet']
    parts.extend([
        f"The candidate recovered **{ev['correct']:,} of 18,354 evaluation pairs "
        f"({ev['correct']/ev['eligible']:.2%})**. It kept all 7,934 correct pairs from "
        f"[Beta 3](../beta3/FIELDS.md), added {ev['gained']:,} and accepted no incorrect pairs. "
        f"Container and Landscape Quiet accounted for 5,611 misses in Beta 3. The candidate "
        f"recovered {quiet['gained']:,} of them, leaving {quiet['missed']:,}. The two sources "
        f"overlap the issue categories below.",
        '',
        'The 386 comparisons use picture evidence only. Both input orders must agree in the Rust CLI '
        'and the Rust-backed FFmpeg framealign filter. Count each target once. Separate audio controls '
        'are outside these percentages. The evaluation footage has been examined before. Results '
        'describe these short tests only.',
        '',
        '## Release comparison', ''
    ])

    def table(items):
        parts.extend([
            '| Scope | Cases | Eligible | Beta 3 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|'])
        for label, key in items:
            v = totals[key]
            ratio = f"{v['correct']/v['eligible']:.2%}" if v['eligible'] else '—'
            empty = (f"{v['empty_before']} → {v['empty']} of {v['target_cases']}"
                     if v['target_cases'] else '—')
            parts.append(f"| {label} | {v['cases']} | {v['eligible']:,} | {v['prior']:,} | "
                         f"{v['correct']:,} | {ratio} | {v['gained']:,} | {v['lost']:,} | "
                         f"{v['wrong']} | {v['extra']} | {empty} |")
        parts.append('')

    table([('Development', 'development/all'), ('Evaluation', 'evaluation/all'),
           ('Two low-motion sources in evaluation', 'evaluation/two-quiet')])
    parts.extend(['An empty comparison has eligible targets but no returned pairs. '
                  'Wrong means an incorrect answer at an eligible position. Extra means an answer at a '
                  'position with no unique target. Each lost coordinate fails verification, even '
                  'if a different new match replaces it in the totals.', '',
                  '## Evaluation by issue', ''])
    groups = {'field': 'Fields and deinterlacing', 'rate': 'Frame rate and timing',
              'edits': 'Edits and gaps', 'picture': 'Picture changes',
              'compression': 'Compression', 'identity': 'Unchanged', 'unrelated': 'Unrelated'}
    table([(label, 'evaluation/group/'+k) for k, label in groups.items()])
    for split in ('development', 'evaluation'):
        parts.extend(['## '+split.title()+' by source', ''])
        table([(k.split('/')[-1], k) for k in sorted(totals) if k.startswith(split+'/source/')])
    parts.extend([
        '## Reproduce', '',
        'The [ledger](audit-both.json) records every case digest, timing observations, changed '
        'traces relative to the [shared maps](../beta3/maps.jsonl), and exact zero-based changes '
        'relative to [Beta 3](../beta3/fields2.json). The [fixed manifest](../beta3/release-scope.json) '
        'pins the inputs, timestamps and eligible pairs. The audit reconstructs the saved observations '
        'and checks the counts without opening any video. Use Python and NumPy as in '
        '[the benchmark](../../README.md#reproduce-a-case). Run from this directory.', '',
        '```sh', 'python3 -IB recovery.py', 'python3 -IB test_recovery.py', '```', '',
        'For a video replay, follow [the cache instructions](../../RUNS.md) for the 13 non-reserve '
        'sources. Use the matching Rust CLI and patched FFmpeg executables named framealign and '
        'ffmpeg in BUILD. Set CACHE and choose a fresh OUT directory. Keep the same encoder settings '
        'and versions. A different decode or edit map invalidates the comparison.', '',
        '```sh', 'mkdir -p "$OUT"',
        'python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split development',
        'python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split evaluation',
        'python3 -IB recovery.py --run "$OUT"', '```', '',
        'The runner checks both FFmpeg outputs against the decoded pictures, as well as the indices, '
        'timestamps, distances, step sizes and gap hints. The audit compares the deterministic trace '
        'of every case with the saved result. CPU timings and executable hashes may differ on another build.', ''
    ])
    return chr(10).join(parts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, help='Check a complete release replay directory')
    p.add_argument('--report', type=Path, help='Write the verified Markdown report')
    p.add_argument('--core', help='FrameAlign source revision for the report')
    p.add_argument('--filter', help='FFmpeg adapter source revision for the report')
    args = p.parse_args()
    ensure(bool(args.core) == bool(args.filter), 'Specify both source pins or neither')
    rows, old = inputs()
    result = read(SAVED)
    totals = verify(rows, old, result)
    for k in ('development/all', 'evaluation/all', 'evaluation/two-quiet'):
        print(k, dict(totals[k]))
    if args.run:
        same = compare_run(rows, result, args.run)
        print('386 traces reproduced. Matching executable fingerprints:', same)
    if args.report:
        args.report.write_text(markdown(totals, args.core, args.filter), encoding='utf-8')


if __name__ == '__main__':
    main()
