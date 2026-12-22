# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit the paired native replay and verify picture changes and compressed sources."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent

sys.path.insert(0, str(HERE.parent / 'beta5'))
import anchors
from anchors import previous, fc, ensure, m, read

SAVED = HERE / 'audit-both.json'
PIN = '1c630b0b7385bc1c09d2999fe7075b3a5efe63abc46d5edbc79a2c29ba056d20'


def inputs():
    rows, earlier = anchors.inputs()
    ensure(m.sha(anchors.SAVED) == PIN, 'Changed Beta 5 ledger')
    baseline = read(anchors.SAVED)
    anchors.verify(rows, earlier, baseline)
    return rows, baseline


def verify(rows, old, result):
    return previous.verify(rows, old, result)


def markdown(totals, core, adapter):
    parts = ['# Beta 6 · Same-clock recovery', '']
    for rev in (core, adapter):
        ensure(re.fullmatch('[0-9a-f]{40}', rev or ''), 'Expected a full source revision')
    parts += [f'[FrameAlign](https://github.com/groovybits/framealign/tree/{core}) · '
              f'[FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/{adapter})', '']
    ev = totals['evaluation/all']
    parts.extend([
        f"Rust and FFmpeg agreed on **{ev['correct']:,} of {ev['eligible']:,} evaluation pairs "
        f"({ev['correct']/ev['eligible']:.2%})**. They retained all {ev['prior']:,} Beta 5 pairs, "
        f"recovered {ev['gained']:,} and left {ev['missed']:,} unanswered. The fixed replay found "
        "zero incorrect, extra or lost pairs. These are picture-only results on the pinned inputs. "
        "Browser previews use a different sampling path. The two reserve sources remain unopened.", '',
        'The largest gains came from graphics, changes in brightness and contrast, and resizing. '
        'The new pass also found correspondences on some deinterlaced material and around interruptions. '
        'Rate-conversion coverage stayed unchanged. See the [method and separate controls](README.md).', '',
        '## Release comparison', ''])
    def table(items):
        parts.extend([
            '| Scope | Cases | Eligible | Beta 5 | Beta 6 | Coverage | Gained | Lost | Wrong | Extra | Empty before → after |',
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
        'relative to [Beta 5](../beta5/audit-both.json). The [fixed manifest](../beta3/release-scope.json) '
        'pins the inputs, timestamps and eligible pairs. The audit reconstructs the saved observations '
        'and checks the counts without opening any video. Use Python and NumPy as in '
        '[the benchmark](../../README.md#reproduce-a-case). Run from this directory.', '',
        '```sh', 'python3 -IB picture.py', 'python3 -IB test_picture.py', '```', '',
        'For a video replay, follow [the cache instructions](../../RUNS.md) for the 13 non-reserve '
        'sources. Use the matching Rust CLI and patched FFmpeg executables named framealign and '
        'ffmpeg in BUILD. Set CACHE and choose a fresh OUT directory. Keep the same encoder settings '
        'and versions. A different decode or edit map invalidates the comparison.', '',
        '```sh', 'mkdir -p "$OUT"',
        'python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split development',
        'python3 -IB ../beta3/release_replay.py --build "$BUILD" --cache "$CACHE" --out "$OUT" --split evaluation',
        'python3 -IB picture.py --run "$OUT"', '```', '',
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
        args.report.write_text(markdown(totals, args.core, args.filter), encoding='utf-8')


if __name__ == '__main__':
    main()
