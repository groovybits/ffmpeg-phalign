# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare two regional cadence builds against pre-encode picture identities.

Put benchmark and benchmark/experiments/cadence-repeat on PYTHONPATH.
Every coordinate in the result is [source, delivery], even for reverse runs.
Hints are unscored. Their agreement with the input truth is diagnostic only.
"""
from collections import Counter
from pathlib import Path
import re
import subprocess

import compare
import run


FIELDS = ('reference candidate distance tier scene_peer scope left_step right_step '
          'run phase_milli center_sad ring_sad').split()


def _verify_hints(ff, x, y, data):
    """Check all fields against a second filter invocation in microsecond ticks."""
    hints = data['gap_hints']
    if hints['scored'] is not False or hints['fields'] != FIELDS:
        raise RuntimeError('Unexpected gap hint schema or scoring flag')
    if not hints['rows']:
        return
    options = compare.OPTIONS + ':regional_recovery=1:cadence_recovery=1'
    graph = ('[0:v:0]settb=expr=1/1000000[u];[1:v:0]settb=expr=1/1000000[v];'
             f'[u][v]framealign={options}[a][b]')
    cmd = [ff, '-nostdin', '-hide_banner', '-nostats', '-xerror', '-filter_complex_threads', '1']
    for path in (x, y):
        cmd += ['-protocol_whitelist', 'file,pipe', '-threads', '1', '-i', path]
    cmd += ['-filter_complex', graph, '-map', '[a]', '-map', '[b]', '-f', 'null', '-']
    log = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                         check=True, timeout=120).stderr.decode(errors='replace')
    left, right = (data[side + '_timing']['pts_us'] for side in ('left', 'right'))
    expected = []
    for row in hints['rows']:
        i, j = row[:2]
        if len(row) != len(FIELDS) or not (0 <= i < len(left) and 0 <= j < len(right)):
            raise RuntimeError(f'Invalid gap hint {row}')
        expected.append([*row, left[i], right[j]])
    actual = [list(map(int, row)) for row in re.findall(compare.HINT, log)]
    if (re.findall(r'gap_hints=(\d+) scored=0', log) != [str(len(expected))]
            or len(re.findall(r'\bgap_hint\b', log)) != len(expected) or actual != expected):
        raise RuntimeError('FFmpeg hint values or timestamps differ from the Rust report')


def audit(name: str, a: Path, b: Path, truth: list[int | None], baseline: Path, trial: Path) -> dict:
    """Count each available original once. Fail on any lost pair or new false pair."""
    counts = Counter(i for i in truth if i is not None)
    report = dict(case=name, profile='regional', eligible=len(counts),
                  unique=sum(n == 1 for n in counts.values()), deliveries=len(truth))
    maps = {}
    for direction, x, y in [('forward', a, b), ('reverse', b, a)]:
        reverse = direction == 'reverse'
        # run.run calls outputs.check, which verifies ordered logs, distances
        # and the physical SHA-256 frame hashes on both output pins.
        old, new = [run.run(build, x, y, True, 'regional') for build in (baseline, trial)]
        for data in (old, new):
            n, m = data['left_count'], data['right_count']
            source, delivery = (m, n) if reverse else (n, m)
            if (delivery != len(truth) or any(not 0 <= i < source for i in counts)
                    or data['matched_count'] != len(data['pairs'])):
                raise RuntimeError(f'{name}/{direction}: inconsistent input truth or pair count')
        _verify_hints(trial / 'ffmpeg', x, y, new)

        def orient(i, j):
            return (j, i) if reverse else (i, j)

        def pairs(data):
            return [(*orient(i, j), d) for i, j, d in data['pairs']]

        def wrong(rows):
            return [[i, j] for i, j, *_ in rows if truth[j] != i]

        before, after = pairs(old), pairs(new)
        prior, current = set(before), set(after)
        added = [[i, j] for i, j, d in after if (i, j, d) not in prior]
        lost = [[i, j] for i, j, d in before if (i, j, d) not in current]
        errors = wrong(added)
        if errors or lost:
            raise RuntimeError(f'{name}/{direction}: new wrong {errors}, lost or changed {lost}')
        hints = [list(orient(i, j)) for i, j, *_ in new['gap_hints']['rows']]
        for side in (0, 1):
            used = {r[side] for r in after}
            indices = [r[side] for r in hints]
            if used.intersection(indices) or indices != sorted(set(indices)):
                raise RuntimeError(f'{name}/{direction}: hint reuses a pair or is out of order')
        maps[direction] = before, after
        correct = len(after) - len(wrong(after))
        report[direction] = dict(
            before=len(before) - len(wrong(before)), correct=correct,
            missed=len(counts) - correct,
            unique_correct=sum(counts[i] == 1 and i == truth[j] for i, j, _ in after),
            prior_wrong=wrong(before), wrong=wrong(after), added=added,
            new_correct=len(added) - len(errors), new_wrong=errors, lost=lost,
            hints=hints, hint_correct=len(hints) - len(wrong(hints)), hint_wrong=wrong(hints))
    prior, current = maps['forward']
    report['prior_transposed'] = prior == maps['reverse'][0]
    report['transposed'] = current == maps['reverse'][1]
    report['hints_transposed'] = report['forward']['hints'] == report['reverse']['hints']
    return report


def totals(rows, direction='forward'):
    """Summarize one input order without counting the reverse runs twice."""
    summary = {k: sum(r[k] for r in rows) for k in ('eligible', 'unique', 'deliveries')}
    for k in ('before', 'correct', 'new_correct', 'unique_correct', 'missed', 'hint_correct'):
        summary[k] = sum(r[direction][k] for r in rows)
    for k in ('prior_wrong', 'wrong', 'added', 'new_wrong', 'lost', 'hints', 'hint_wrong'):
        summary[k] = sum(len(r[direction][k]) for r in rows)
    return summary
