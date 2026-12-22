# SPDX-License-Identifier: LGPL-2.1-or-later
"""For each context, toggle only source 33. No matcher calls or ground-truth feedback."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from context import cases
from run import fixture, sha, room, ensure, templates, scores, CENTERS, np


def isolate(root, cache, ff, rows, floor):
    test = fixture.test
    src = test.m.source(test.bench.BY_ID['crew'], cache, root, True, floor).resolve()
    paths, meta, gold, _ = test.assemble(root, {'crew':src}, ('crop','crew','crew','different'), {'crew':48})
    ideal = list(templates(root))
    ref = fixture.cells(fixture.decode(ff, paths[0], 48), crop=True)
    control = {}
    for ids, row in zip(cases(), rows, strict=True):
        room(root, floor)
        with TemporaryDirectory(dir=root) as tmp:
            holes = {(i,j) for i,j in gold if i in ids}
            b = fixture.changed(Path(tmp), src, 48, 'crew', 'crop', holes, 1)[0] if ids else paths[1]
            ensure(row['edits'] == ids and [meta[0]['sha256'], sha(b)] == row['streams'],
                   'Context encoding changed')
            actual = fixture.decode(ff, b, 43)
            if 33 not in ids:
                control[tuple(ids)] = actual
                continue
            fixed = [i for i in ids if i != 33]
            clean = control.pop(tuple(fixed))
            diff = actual != clean
            changes = [np.count_nonzero(diff[:, a:b], axis=(1,2)).tolist()
                       for a,b in ((0,480), (480,600), (600,720))]
            signal = list(scores(ref, fixture.cells(clean), fixture.cells(actual), ideal))
            yield dict(fixed=fixed, changed_yuv=changes, score=signal[CENTERS.index(33)])
    ensure(not control, 'Unpaired context')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('cache','ffmpeg','context','out'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.floor_gib < 0:
        p.error('negative reserve')
    rows = [json.loads(s) for s in args.context.read_text().splitlines()]
    with TemporaryDirectory(dir=args.out.parent) as d, args.out.open('x') as out:
        for row in isolate(Path(d).resolve(), args.cache, args.ffmpeg.resolve(strict=True),
                           rows, args.floor_gib*2**30):
            print(json.dumps(row, separators=(',', ':')), file=out)
            print(row['fixed'], [n[28] for n in row['changed_yuv']], row['score'])
