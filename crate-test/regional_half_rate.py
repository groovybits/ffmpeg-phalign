# SPDX-License-Identifier: LGPL-2.1-or-later
"""Differential 30 to 15 fps stress test with generated pictures and a shared clock.

Pass the FFmpeg bridge directory, previous regional CLI and patched FFmpeg,
then the new CLI and patched FFmpeg. Both versions must expose the regional
support and phase counters. Known wrong pairs are counted separately from new
mistakes. The 22 development controls do not estimate real-world accuracy.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import beta_cases
import regional_verify as verify


def cases():
    """Half-open intervals refer to 15 Hz output ticks. Offsets use 30 Hz ticks."""
    for weight in (5, 15, 25):
        yield f'full-{weight}', 0, 45, 1, weight, 33, False
        yield f'short-{weight}', 16, 24, 1, weight, 33, False
        yield f'restart-{weight}', 16, 22, 1, weight, 33, True
    yield 'gap', 0, 0, 1, 0, 33, True
    for name, start, end, offset, crf in (
        ('back', 1, 45, -1, 33),
        ('back-short', 16, 24, -1, 33),
        ('early', 6, 14, 1, 33),
        ('late', 31, 39, 1, 33),
        ('front-q30', 0, 45, 1, 30),
        ('front-q36', 0, 45, 1, 36),
        ('back-q30', 1, 45, -1, 30),
        ('tiny', 17, 20, 1, 33),
        ('one', 18, 19, 1, 33),
        ('two', 32, 34, 1, 33),
        ('dark', 10, 33, -1, 36),
        ('skip2', 0, 44, 2, 33),
    ):
        yield name, start, end, offset, 5, crf, False


def paired(cli, ff, paths, raw, root):
    for order in (1, -1):
        files = paths[::order]
        data = verify.comparison(cli, files, assisted=False, clock=True)
        verify.check_graph(ff, files, raw[::order], data, False, root, clock=True)
        mapped = {tuple(row[:2][::order]): row[2] for row in data['pairs']}
        assert len(mapped) == len(data['pairs'])
        added = {tuple(row[::order]) for row in data['regional']['added']}
        assert added <= mapped.keys()
        locked = {pair: bits for pair, bits in mapped.items() if pair not in added}
        if order == 1:
            forward = locked, added, mapped
        else:
            assert forward == (locked, added, mapped), (cli, paths, 'order mismatch')
    return locked, added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('bridge', 'baseline', 'baseline_ff', 'cli', 'ff'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode

    beta_cases.verify()
    _, (source, _), (sound, _) = next(
        row for row in beta_cases.cases()
        if row[0]['scene'] == 'beacon' and row[0]['case'] == 'half_rate')
    totals = Counter()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ref = verify.encode(root, 'a', source, sound, 20, 30)
        ref_raw = decode(ref)
        for name, start, end, offset, weight, crf, gap in cases():
            ids = list(range(0, len(source), 2))
            if gap:
                del ids[16:20]
            target = source[ids].copy()
            for j in range(start, end):
                current = source[ids[j]].astype('i4')
                neighbor = source[ids[j] + offset].astype('i4')
                target[j] = ((100 - weight) * current + weight * neighbor + 50) // 100
                assert (target[j] != current).any()
            gold = {(i, j) for j, i in enumerate(ids) if not start <= j < end}
            enc = verify.encode(root, name, target, sound[:2 * len(ids)], crf, 15)
            paths, raw = [ref, enc], [ref_raw, decode(enc)]
            locked, old = paired(args.baseline, args.baseline_ff, paths, raw, root)
            after, new = paired(args.cli, args.ff, paths, raw, root)
            assert locked == after, (name, 'first pass changed')
            lost, wrong = (old - new) & gold, (new - old) - gold
            counts = dict(cases=1, eligible=len(gold), locked_good=len(locked.keys() & gold),
                          locked_wrong=len(locked.keys() - gold), previous_good=len(old & gold),
                          previous_wrong=len(old - gold), retained_wrong=len((old & new) - gold),
                          corrected=len((old - new) - gold), gained=len((new - old) & gold),
                          lost=len(lost), new_wrong=len(wrong))
            totals.update(counts)
            print(name, json.dumps(counts, sort_keys=True), flush=True)
            if lost or wrong:
                print(name, 'lost', sorted(lost), 'new wrong', sorted(wrong), flush=True)
    print(json.dumps(totals, sort_keys=True))
    assert totals['cases'] == 22
    assert totals['lost'] == totals['new_wrong'] == 0, totals


if __name__ == '__main__':
    main()
