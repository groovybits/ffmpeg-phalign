# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit the paired native replay and intersect new coordinates with prior timing proposals."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'beta4'))
import recovery as previous
from recovery import fc, read, ensure, m

SAVED = HERE / 'audit-both.json'
PIN = '23d707521cf63e8b797848269b8f734a64e5acc5ea6c3534cd55769604b07c0e'


def inputs():
    rows, earlier = previous.inputs()
    ensure(m.sha(previous.SAVED) == PIN, 'Changed Beta 4 ledger')
    baseline = read(previous.SAVED)
    previous.verify(rows, earlier, baseline)
    return rows, baseline


def proposals(points):
    """Compute possible coordinates before looking at any candidate or truth."""
    steps = []
    for (i, j), (x, y) in zip(points, points[1:]):
        a, b = x - i, y - j
        ensure(min(a,b)>0, 'Nonmonotone map')
        steps.append((2,1) if a == 2*b else (1,2) if b == 2*a else None)
    for k, step in enumerate(steps):
        if step is None or not ((k and steps[k-1] == step) or steps[k+1:k+2] == [step]):
            continue
        i, j = points[k]
        x, y = step
        for n in range(1, (points[k+1][0]-i)//x):
            yield i+x*n, j+y*n


def inventory(rows, prior, current):
    counts = defaultdict(Counter)
    for name, r in rows.items():
        group = fc.category(r['case'])
        trace, old = fc.unpack(r, prior['cases'][name])
        _, new = fc.unpack(r, current['cases'][name])
        pool = set(proposals(trace['pairs'])) if group in ('field','rate') else set()
        ensure(pool <= fc.validate_truth(r) - old, 'Changed proposal set at '+name)
        ensure(new-old <= pool, 'Unexpected addition at '+name)
        if not pool:
            continue
        for key in ('all', group, 'source/'+r['source']):
            counts[r['split']+'/'+key].update(proposed=len(pool), gained=len(new-old),
                                              remaining=len(pool-(new-old)))
    for split, wanted in [('development',(308,83,225)), ('evaluation',(808,278,530))]:
        ensure(tuple(counts[split+'/'+g]['proposed'] for g in ('all','field','rate')) == wanted,
               'Unexpected proposal count')
    return counts


def verify(rows, old, result):
    totals = previous.verify(rows, old, result)
    inventory(rows,old,result)
    return totals


def markdown(totals, proposals_by_group, core, adapter):
    parts = ['# Beta 5 research · Three timing anchors and nine picture regions', '']
    for rev in (core, adapter):
        ensure(re.fullmatch('[0-9a-f]{40}', rev), 'Expected full revisions')
    parts.extend([f'[FrameAlign](https://github.com/groovybits/framealign/tree/{core}) · '
                  f'[FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/{adapter})', ''])
    ev = totals['evaluation/all']
    q = proposals_by_group['evaluation/all']
    parts.extend([
        f"The native candidate recovered **{q['gained']} of {q['proposed']} proposals "
        f"({q['gained']/q['proposed']:.2%})**. It kept all 8,304 previous evaluation pairs. "
        f"That brings coverage to **{ev['correct']:,} of {ev['eligible']:,} ({ev['correct']/ev['eligible']:.2%})**. "
        f"{ev['missed']:,} remain unanswered. No incorrect or extra pairs were emitted on the fixed replay.",
        '',
        'The Rust CLI and the Rust-backed FFmpeg framealign filter must agree, including both input orders. '
        'Each eligible target counts once. Audio and transport controls are separate. These short clips informed '
        'development. These results describe familiar examples and cannot establish accuracy on new footage.',
        '',
        '## Timing proposals from the Beta 4 maps', '',
        'A proposal is an unfilled integer position between two accepted pairs with 2:1 or 1:2 spacing. '
        'The next interval on at least one side must have the same ratio. Compute these positions from the '
        'previous picture maps alone, before looking at truth or the new output. On these tests all 808 '
        'evaluation proposals happen to be correct. Timing alone cannot be trusted across an edit.',
        '',
        '| Evaluation | Proposed | Recovered | Remaining |',
        '|---|---:|---:|---:|'])
    for name in ['rate','field','all'] + sorted(k[11:] for k in proposals_by_group if k.startswith('evaluation/source/')):
        v=proposals_by_group['evaluation/'+name]
        parts.append(f"| {name.split('/')[-1]} | {v['proposed']} | {v['gained']} | {v['remaining']} |")
    parts.extend(['', 'The first three rows give the two categories and their total. The remaining rows break '
                  'the same proposals down by source. The [transport controls](TRANSPORT.md) use known edits.',
                  '', '## Release comparison', ''])
    def table(items):
        parts.extend([
            '| Scope | Cases | Eligible | Beta 4 | Candidate | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |',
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
        'relative to [Beta 4](../beta4/audit-both.json). The [fixed manifest](../beta3/release-scope.json) '
        'pins the inputs, timestamps and eligible pairs. The audit reconstructs the saved observations '
        'and checks the counts without opening any video. Use Python and NumPy as in '
        '[the benchmark](../../README.md#reproduce-a-case). Run from this directory.', '',
        '```sh', 'python3 -IB anchors.py', 'python3 -IB test_anchors.py', '```', '',
        'For a video replay, follow [the cache instructions](../../RUNS.md) for the 13 non-reserve '
        'sources. Use the matching Rust CLI and patched FFmpeg executables named framealign and '
        'ffmpeg in BUILD. Set CACHE and choose a fresh OUT directory. Keep the same encoder settings '
        'and versions. A different decode or edit map invalidates the comparison.', '',
        '```sh', 'mkdir -p "$OUT"',
        'python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split development',
        'python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split evaluation',
        'python3 -IB anchors.py --run "$OUT"', '```', '',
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
        same = previous.compare_run(rows, result, args.run)
        print('386 traces reproduced. Matching executable fingerprints:', same)
    if args.report:
        args.report.write_text(markdown(totals, inventory(rows, old, result), args.core, args.filter), encoding='utf-8')


if __name__ == '__main__':
    main()
