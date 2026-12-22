# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify later field controls against Beta 3, allowing only known correct additions."""
from collections import Counter
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'beta3'))
import field_controls as controls


def rows(path):
    return [json.loads(x) for x in path.read_text().splitlines()]


def check(candidate):
    baseline = rows(controls.SAVED)
    controls.verify(baseline)
    counts = Counter()
    for new, old in zip(rows(candidate), baseline, strict=True):
        controls.ensure(all(new[k] == old[k] for k in ('spec', 'decoded', 'pts_ms', 'v50')),
                        'Input, clock, or control build changed')
        mode = old['spec'][2]
        if mode == 'hold':
            controls.ensure(new == old, 'Repeated pictures changed')
            counts['holds_unchanged'] += 1
            continue
        before, after = [controls.checked_pairs(row, row['fields2']['pairs']) for row in (old, new)]
        correct = {(i ^ int(mode == 'wrong'), i) for i in range(120)}
        controls.ensure(before <= after <= correct, 'Lost a match or returned a wrong field')
        if before == after:
            controls.ensure(new == old, 'Output drift')
        counts.update(cases=1, added=len(after-before), retained=len(before), correct=len(after))
    return counts


if __name__ == '__main__':
    data = HERE / 'field-checks.jsonl'
    if len(sys.argv) > 1:
        # Use the identical two-order capture with new binaries. Beta 3's
        # own removal-only checker is left untouched.
        import argparse
        p = argparse.ArgumentParser(description=__doc__)
        for k in ('v50', 'fields2', 'cache', 'out'):
            p.add_argument('--'+k, type=Path, required=True)
        p.add_argument('--floor-gib', type=int, default=16)
        args = p.parse_args()
        controls.ensure(args.floor_gib >= 0, 'Invalid disk limit')
        controls.generate(args)
        controls.ensure(rows(data) == rows(args.out), 'Replay differs from saved outputs')
    print(dict(check(data)))
