# SPDX-License-Identifier: LGPL-2.1-or-later
"""Single-picture ticker edits, with both interfaces and input orders."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.brackets.run import changed, ensure, measure, test, room


def probes():
    # One edit at a time for every additional false positive in the fixed ledger.
    parent = Path(__file__).resolve().parents[1]
    before, after = [json.loads((parent / f).read_text())['cases']
                     for f in ('prior.json', 'results.json')]
    prior = {tuple(row['streams']): row['wrong'] for row in before}
    for row in after:
        if not row['dose']:
            continue
        geom, title, _, _ = row['name'].split('.')
        starts = test.FRESH if 'fresh' in row['file'] else test.STARTS
        for i, j in row['wrong']:
            if [i, j] not in prior[tuple(row['streams'])]:
                yield 'isolated', title, starts[title], geom, i, row['dose']
    # Separate window and ticker setup. Choose positions before decoding
    # any result, in both directions and on both sides of the deletion.
    for title, start in [('crew', 0), ('bus', 0)]:
        yield 'control', title, start, 'crop', 0, 0
        for i in (8, 17, 32, 40):
            for dose in (-1, 1):
                yield 'probe', title, start, 'crop', i, dose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--floor-gib', type=int, default=16)
    for name in ('cache', 'before', 'after', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check output and reserve')
    floor = args.floor_gib * 2**30
    builds = [(d.resolve()/'framealign', d.resolve()/'ffmpeg') for d in (args.before, args.after)]
    with TemporaryDirectory() as td:
        root = Path(td).resolve()
        srcs = {k: test.m.source(test.bench.BY_ID[k], args.cache, root, True, floor).resolve()
                for k in ('crew', 'bus', 'akiyo')}
        with args.out.open('x') as out:
            for group, title, start, geom, i, dose in probes():
                room(root, floor)
                with TemporaryDirectory(dir=root) as job:
                    tmp = Path(job)
                    spec = geom, title, title, 'different'
                    paths, info, gold, _ = test.assemble(tmp, srcs, spec, {title: start})
                    clean = info[1]['sha256']
                    if dose:
                        hole = next(pair for pair in gold if pair[0] == i)
                        (tmp / "variant").mkdir()
                        paths[1], info[1] = changed(tmp / "variant", srcs[title], start, title, geom, [hole], dose)
                        gold.remove(hole)
                    old, new = [measure(tmp, b, paths, info, gold)[0] for b in builds]
                    ensure((old & gold) <= new and new <= old, 'Lost correct or new pair')
                    row = dict(case=[group, title, start, geom, i, dose], clean=clean,
                               streams=[s['sha256'] for s in info], before=sorted(old),
                               after=sorted(new), wrong=sorted(new-gold))
                    print(json.dumps(row), file=out, flush=True)
                    print(row['case'], len(new & gold), sorted(old-new), row['wrong'], flush=True)


if __name__ == '__main__':
    main()
