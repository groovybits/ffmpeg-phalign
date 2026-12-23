# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit the stored exposure maps or run the same checks on a local pair."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import compare
from exposures import plans, truth, assemble


def digest(frames):
    h = sha256()
    for frame in frames:
        h.update(frame)
    return h.hexdigest()


def clocks(plan):
    return [[1000*(v-side[0]) for v in side] for side in plan['pts']]


def replay(plan, cli, ffmpeg):
    """compare.run cross-checks both filter pads against the decoded pictures."""
    audits = []
    checks = []
    verify = compare._verify

    def audit(log, report, outputs, frames):
        result = verify(log, report, outputs, frames)
        pts = [report[k+'_timing']['pts_us'] for k in ('left', 'right')]
        assert pts == clocks(plan)[::order], 'Input presentation timestamps changed'
        hashes = [sha256(p.read_bytes()).hexdigest() for p in outputs]
        audits.append(([row[2] for row in report['pairs']], hashes[::order]))
        return result

    with TemporaryDirectory() as temp:
        root = Path(temp)
        paths, raw = assemble(plan, root)
        for order in (1, -1):
            with patch.object(compare, '_verify', audit):
                mapping = compare.run(cli, ffmpeg, 'regional', paths[::order], raw[::order], root)
            checks.append([list(pair[::order]) for pair in mapping])
        assert checks[0] == checks[1] and audits[0] == audits[1], 'Order disagreement'
        distances, pads = audits[0]
        return dict(inputs=[digest(side) for side in raw], pairs=checks[0],
                    distances=distances, pads=pads)


def validate(plan, row):
    for key in ('inputs', 'pads'):
        assert len(row[key]) == 2 and all(len(bytes.fromhex(h)) == 32 for h in row[key])
    a, b = plan['labels']
    pairs = row['pairs']
    assert len(row['distances']) == len(pairs)
    assert all(isinstance(d, int) and 0 <= d <= 64 for d in row['distances'])
    assert all(0 <= i < len(a) and 0 <= j < len(b) for i, j in pairs)
    assert all(i < p and j < q for (i, j), (p, q) in zip(pairs, pairs[1:]))
    expected = truth(plan)
    accepted = {tuple(pair) for pair in pairs}
    hits = expected & accepted
    off = accepted - expected
    return Counter(cases=1, targets=len(expected), correct=len(hits),
                   missed=len(expected - hits), false_pairs=len(off),
                   affected_cases=int(bool(off)), exact_cases=int(accepted == expected))


def main():
    if not __debug__:
        sys.exit('Assertions are required. Use python3 -IB without -O.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path)
    parser.add_argument('--ffmpeg', type=Path)
    parser.add_argument('--out', type=Path, help='Write a new result file, never overwrite')
    parser.add_argument('--case', choices=[p['id'] for p in plans()])
    args = parser.parse_args()
    if bool(args.cli) != bool(args.ffmpeg) or (args.out and not args.cli):
        parser.error('Supply --cli and --ffmpeg together to run new measurements.')
    if args.out and args.out.exists():
        parser.error('Choose a new output file.')
    baseline = json.loads((HERE/'beta7.json').read_text())
    assert set(baseline) == {p['id'] for p in plans()}
    seen = {}
    totals = defaultdict(Counter)
    for plan in plans():
        name = plan['id']
        if args.case and args.case != name:
            continue
        old = baseline[name]
        validate(plan, old)
        row = old
        if args.cli:
            row = replay(plan, args.cli, args.ffmpeg)
            if old['inputs'] != row['inputs']:
                raise ValueError(f'{name} decoded differently. Check FFmpeg, libx264 and NumPy versions.')
            if row['pairs'] == old['pairs']:
                assert row['pads'] == old['pads'], 'Unchanged pairs with changed pictures'
        delta = validate(plan, row)
        prior = set(map(tuple, old['pairs']))
        current = set(map(tuple, row['pairs']))
        good = truth(plan)
        delta.update(lost=len((prior-current)&good), gained=len((current-prior)&good),
                     new_false=len((current-prior)-good), removed_false=len((prior-current)-good))
        seen[name] = row
        group = 'court and readout' if plan['scene'] in ('court', 'readout') else 'first three scenes'
        totals[group].update(delta)
        if delta['false_pairs'] or delta['lost'] or delta['removed_false']:
            print(name, dict(delta))
    for k, v in totals.items():
        print(k, dict(v))
    if args.out:
        with args.out.open('x') as f:
            json.dump(seen, f, sort_keys=True, separators=(',', ':'))
            f.write('\n')


if __name__ == '__main__':
    main()
