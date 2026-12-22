# SPDX-License-Identifier: LGPL-2.1-or-later
"""Run opt-in 4:5 recovery through the CLI and both FFmpeg output pins."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile

import challenges
import holdout
import interventions
from natural import natural
import probes
import run
import score_seed

GROUPS = ['opening', 'additional', 'edits', 'planes', 'isolated', 'generated']


def fixtures(group, root, cache):
    if group == 'opening':
        for name, a, b, truth, details in natural.cases(root, cache, True):
            yield name, a, b, truth, details
    elif group == 'isolated':
        yield from interventions.cases(root, cache)
    elif group == 'generated':
        for row in run.fixtures(root):
            yield (*row, {})
    else:
        source = {'additional': holdout, 'edits': challenges, 'planes': probes}[group]
        for row in source.cases(root, cache):
            yield (*row, {})


def audit(item, baseline, trial):
    name, a, b, truth, info = item
    row = score_seed.audit(name, a, b, truth, baseline, trial)
    if not row['transposed'] or not row['hints_transposed']:
        raise RuntimeError(f'{name}: reversed maps do not agree')
    # Keep only one copy of the coordinates after testing both directions.
    if row.pop('reverse') != row['forward']:
        raise RuntimeError(f'{name}: score changed in reverse')
    scores = row.pop('forward')
    row.update(scores, **info)
    if name == 'target' and (row['before'], row['correct']) != (48, 48):
        raise RuntimeError('Loss of the previously verified synthetic target')
    print(name, row['before'], row['correct'], len(row['wrong']), len(row['hints']),
          len(row['hint_wrong']), flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('baseline', 'trial', 'cache', 'out'):
        parser.add_argument('--' + field, type=Path, required=True)
    parser.add_argument('--group', nargs='+', choices=GROUPS, default=GROUPS)
    parser.add_argument('--jobs', type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    baseline, trial, cache = [p.resolve() for p in (args.baseline, args.trial, args.cache)]
    os.environ['FRAMEALIGN_FFMPEG'] = str(baseline / 'ffmpeg')
    args.out.mkdir(exist_ok=True)
    for group in args.group:
        with tempfile.TemporaryDirectory(dir=args.out) as d, ThreadPoolExecutor(args.jobs) as pool:
            items = fixtures(group, Path(d).resolve(), cache)
            rows = list(pool.map(lambda item: audit(item, baseline, trial), items))
            rows.sort(key=lambda r: r['case'])
        # One JSON object per case to make additions and omissions reviewable.
        (args.out / (group + '.jsonl')).write_text(''.join(json.dumps(r) + '\n' for r in rows))


if __name__ == '__main__':
    main()
