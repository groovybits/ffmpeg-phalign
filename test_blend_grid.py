"""Vary blend strength and H.264 compression independently on the tail scenes.

Pass the Rust CLI, Rust-enabled FFmpeg and a fresh JSON output path. Use
--check to compare the per-frame results with a prior report. All inputs
are generated in a temporary directory. Nothing is fetched or uploaded.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_tail_context import N, TAIL, decode, edit, encode, matches, score, tail_scenes, write


def measure(cli, ff):
    for pattern in ('dials', 'slats'):
        for turn in (False, True):
            scene = pattern + ('-turn' if turn else '-straight')
            source = tail_scenes.scene(pattern, turn)
            original = set(map(bytes, source))
            assert len(original) == N
            _, mask = edit(source, 15)
            assert len(mask) == 38 and not mask & TAIL
            for force in (False, True):
                for crf in (31, 39):
                    with TemporaryDirectory() as tmp:
                        root = Path(tmp).resolve()
                        ref = root/'reference.mkv'
                        encode(ref, source)
                        assert np.array_equal(source, decode(ref))
                        for percent in (0, 5, 15):
                            pixels, altered = edit(source, percent)
                            assert altered == (mask if percent else set())
                            assert all(bytes(pixels[i]) not in original for i in altered)
                            path = root/f'blend-{percent}.mkv'
                            keys = write(path, pixels, crf, force)
                            pairs = matches(cli, ff, ref, path, N, N)
                            truth = {(i, i) for i in range(N) if i not in altered}
                            result = score(pairs, truth, altered)
                            common = {i for i, j in pairs if i == j and i not in mask}
                            yield dict(scene=scene, crf=crf, force=force, percent=percent,
                                       keys=keys, common_hits=sorted(common),
                                       wrong_pairs=sorted([i, j] for i, j in pairs - truth),
                                       **result)


def summarize(rows):
    totals = {}
    for crf in (31, 39):
        for percent in (0, 5, 15):
            group = [r for r in rows if (r['crf'], r['percent']) == (crf, percent)]
            assert len({(r['scene'], r['force']) for r in group}) == len(group) == 8
            stats = Counter()
            for r in group:
                for field in ('eligible', 'correct', 'missed', 'accepted', 'wrong', 'wrong_on_blends'):
                    stats[field] += r[field]
                stats['common_hits'] += len(r['common_hits'])
                stats['tail_hits'] += len(r['tail_hits'])
            assert stats['eligible'] == stats['correct'] + stats['missed']
            assert stats['accepted'] == stats['correct'] + stats['wrong']
            totals[f'crf{crf}-mix{percent}'] = dict(stats)
    return totals


def main():
    if not __debug__:
        raise SystemExit('Assertions must be enabled')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ff', type=Path)
    p.add_argument('report', type=Path)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    if not args.check and args.report.exists():
        p.error('Choose a fresh report filename')
    rows = list(measure(args.cli.resolve(strict=True), args.ff.resolve(strict=True)))
    assert len(rows) == 48
    if args.check:
        # The earlier study only covered half the edited cells. Guard both
        # overlapping controls and the newly crossed conditions here.
        old = json.loads(Path(__file__).with_name('tail-context.json').read_text())
        by_case = {(r['scene'], r['crf'], r['force'], r['percent']): r for r in rows}
        overlap = 0
        for case in old['rows']:
            if case['group'] != 'new':
                continue
            for key, weight in [('CC', 0), ('MM', case['percent'])]:
                row = by_case[case['scene'], case['crf'], case['force'], weight]
                assert all(row[k] == v for k, v in case['streams'][key].items())
                overlap += 1
        assert overlap == 32
    report = dict(common_per_encode=42, tail_per_encode=len(TAIL), totals=summarize(rows), rows=rows)
    if args.check:
        assert json.loads(json.dumps(report)) == json.loads(args.report.read_text()), 'Result changed'
    else:
        with args.report.open('x') as dest:
            json.dump(report, dest, indent=2)
            dest.write('\n')
    print(json.dumps(report['totals'], indent=2))


if __name__ == '__main__':
    main()
