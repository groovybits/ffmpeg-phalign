# SPDX-License-Identifier: LGPL-2.1-or-later
"""Score the same challenging encodes with v33 and check the source of v36 additions."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from run import HERE, test, measure, changed, ensure, room, compare, targets


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--prior', type=Path, nargs=2, required=True)
    ap.add_argument('--build', type=Path, nargs=2, required=True)
    ap.add_argument('--cache', type=Path, required=True)
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--results', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    prior = [p.resolve(strict=True) for p in args.prior]
    cli, ff = [p.resolve(strict=True) for p in args.build]
    floor = args.floor_gib*2**30
    results = []
    cases = json.loads(args.results.read_text())['cases']
    with TemporaryDirectory() as top:
        root = Path(top).resolve()
        srcs = {k:test.m.source(test.bench.BY_ID[k], args.cache, root, True, floor).resolve()
                for k in test.STARTS}
        for file, starts in [('candidate.json',test.STARTS), ('candidate-fresh.json',test.FRESH)]:
            rows = json.loads((HERE.parent/'program/v36'/file).read_text())['cases']
            for row in rows:
                spec = geom, title, other, mark = row['name'].split('.')
                holes = targets(row)
                if title != other or mark != 'different' or not holes:
                    continue
                room(root, floor)
                with TemporaryDirectory(dir=root) as td:
                    tmp = Path(td)
                    paths, meta, gold, _ = test.assemble(tmp, srcs, spec, starts)
                    for rec in cases:
                        dose = rec['dose']
                        if rec['file'] != file or rec['name'] != row['name'] or not dose:
                            continue
                        room(root, floor)
                        with TemporaryDirectory(dir=tmp) as variant:
                            sub = Path(variant)
                            path, info = changed(sub, srcs[title], starts[title], title, geom, holes, dose)
                            streams = [meta[0]['sha256'], info['sha256']]
                            ensure(streams == rec['streams'], 'Variant encoder drift')
                            truth = gold - set(holes)
                            pairs, _ = measure(sub, prior, [paths[0],path], [meta[0],info], truth)
                            proc = compare._invoke([cli, *compare.FLAGS, '--regional-recovery', paths[0], path],
                                                   env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)), allowed=(0,2))
                            data = json.loads(proc.stdout)
                            ensure([p[:2] for p in data['pairs']] == rec['pairs'], 'Map differs on attribution')
                            added = data['regional']['ticker_added']
                            ensure(set(map(tuple, added)) == set(map(tuple, rec['pairs'])) - pairs,
                                   'Unexplained changes')
                        results.append(dict(file=file, name=row['name'], dose=dose, streams=streams,
                                            pairs=sorted(pairs), wrong=sorted(pairs-truth), added=added))
                        print(file, row['name'], dose, len(pairs), sorted(pairs-truth), flush=True)
    test.bench.put(args.out, dict(scope='v33 in both orders and v36 CLI attribution', cases=results))


if __name__ == '__main__':
    main()
