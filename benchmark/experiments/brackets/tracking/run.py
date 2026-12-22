# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare one paired build to the sealed v40 maps. Use a new output directory."""
import argparse
from itertools import groupby
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2])]
import verify
import predict
import crossover
from predict import fixture, ensure, room, sha

PROFILES = {'profiles': list(predict.PROFILES), 'qp': ['qp'], 'adjacent': ['prior', 'next']}
predict.PROFILES.update({k: (60, 2) for k in PROFILES['adjacent']})
predict.PROFILES.update({f'g{n}': (n, 2) for n in (10, 12, 20, 24)})


def layout(row):
    if 'case' in row:
        _, title, start, geom, _, _ = row['case']
    elif 'file' in row:
        geom, title, _, _ = row['name'].split('.')
        windows = fixture.test.FRESH if 'fresh' in row['file'] else fixture.test.STARTS
        start = windows[title]
    else:
        geom, title, start = 'crop', row['title'], row['start']
    return geom, title, start


def variants(folder, srcs, build, floor, group, rows):
    # Assemble the original decks once for consecutive variants of the same window.
    for (geom, title, start), cases in groupby(rows, layout):
        room(folder, floor)
        with TemporaryDirectory(dir=folder) as top:
            root = Path(top)
            spec = geom, title, title, 'different'
            paths, meta, gold, _ = fixture.test.assemble(root, srcs, spec, {title: start})
            for row in cases:
                room(folder, floor)
                with TemporaryDirectory(dir=root) as tmp:
                    job = Path(tmp)
                    data = verify.inputs(row)
                    holes = verify.edits(group, row)
                    dose = row['case'][-1] if group == 'single' else row['dose']
                    b, info, raw = paths[1], meta[1], root / 'stamped1.y4m'
                    if group == 'single':
                        data['clean'] = info['sha256']
                    if dose:
                        b, info = fixture.changed(job, srcs[title], start, title, geom, holes, dose)
                        raw = job / 'variant.y4m'
                    if group in ('fresh', 'extra'):
                        profile = row['profile']
                        b = job / 'delivery.ts'
                        predict.encode(b, raw, profile, [])
                        info, data['keys'], data['types'] = predict.probe(b, profile, [])
                        data['raw'] = sha(raw)
                    data['streams'] = [meta[0]['sha256'], info['sha256']]
                    ensure(data == verify.inputs(row), 'Changed encode or input')
                    truth = gold - holes
                    pairs, ticker = fixture.measure(job, build, [paths[0], b], [meta[0], info], truth)
                    yield dict(data, pairs=sorted(pairs), ticker=sorted(ticker), wrong=sorted(pairs-truth))


def replay(folder, srcs, build, floor, group, rows):
    if group not in PROFILES and group != 'cross':
        yield from variants(folder, srcs, build, floor, group, rows)
        return
    for cases in predict.cases():
        room(folder, floor)
        with TemporaryDirectory(dir=folder) as tmp:
            inputs = Path(tmp), srcs, cases, build, floor
            if group == 'cross':
                yield from crossover.crossover(*inputs)
            else:
                yield from predict.compare_group(*inputs, PROFILES[group])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ('build', 'cache', 'out'):
        parser.add_argument('--' + k, type=Path, required=True)
    parser.add_argument('--floor-gib', type=int, default=16)
    parser.add_argument('--groups', nargs='+', choices=verify.FILES, default=list(verify.FILES))
    args = parser.parse_args()
    ensure(args.floor_gib >= 0 and len(set(args.groups)) == len(args.groups), 'Invalid reserve or groups')
    floor = args.floor_gib * 2**30
    build = [(args.build / name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    folder = args.out.resolve()
    folder.mkdir(exist_ok=True)
    room(folder, floor)
    titles = ['crew', 'akiyo']
    if set(args.groups) & {'single', 'extra', 'fresh'}:
        titles.append('bus')
    test = fixture.test
    srcs = {k: test.m.source(test.bench.BY_ID[k], args.cache, folder, True, floor).resolve()
            for k in titles}
    for group in args.groups:
        rows = verify.frozen(group)
        results = replay(folder, srcs, build, floor, group, rows)
        with (folder / (group + '.jsonl')).open('x') as out:
            for n, (old, new) in enumerate(zip(rows, results, strict=True), 1):
                # Compare exactly the serialized record. The media runners
                # return coordinate tuples and JSON stores coordinate lists.
                line = json.dumps(new, separators=(',', ':'))
                new = json.loads(line)
                try:
                    _, _, removed = verify.validate(group, old, new)
                except ValueError as exc:
                    raise ValueError(f'{group} row {n} {exc}') from exc
                print(line, file=out, flush=True)
                print(group, n, '/', len(rows), 'rejected', sorted(removed), flush=True)
    verify.audit(folder, args.groups)


if __name__ == '__main__':
    main()
