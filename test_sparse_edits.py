"""Challenge sparse motion checks with edits, repeats and shifted pictures."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_context import scenarios
from test_exposure import cases, maps
from test_paired_zoom import encode


def shifted(src):
    # Move the entire scene by two pixels in both axes and extend the edges.
    out = src.copy()
    for offset, h, w, by in ((0, 144, 256, 2), (36864, 72, 128, 1), (46080, 72, 128, 1)):
        plane = out[:, offset:offset+h*w].reshape(len(src), h, w)
        plane[:] = np.pad(plane[:, :-by, :-by], ((0, 0), (by, 0), (by, 0)), mode='edge')
    return out


def changes(src):
    for name, left, right, ids in scenarios(src):
        if name in ('drops', 'repeated', 'offset_excursion', 'disjoint'):
            yield name, left, right, ids
    yield 'spatial', src, shifted(src), list(range(len(src)))


def run_cases(old, cli, ff, folder):
    for scene, src in cases('patches'):
        index = {f.tobytes(): i for i, f in enumerate(src)}
        for name, left, right, ids in changes(src):
            ref = {index[f.tobytes()]: i for i, f in enumerate(left)}
            if name != 'spatial':
                assert [index[f.tobytes()] for f in right] == ids
            counts = Counter(ids)
            truth = {(ref[k], j) for j, k in enumerate(ids) if k in ref and counts[k] == 1}
            a = folder/f'{scene}-{name}.mkv'
            encode(a, left)
            for crf in (20, 31, 39):
                b = folder/f'{scene}-{name}-{crf}.mkv'
                encode(b, right, crf)
                before, prior = maps(old, None, a, b)
                after, withheld = maps(cli, ff, a, b)
                assert prior.items() <= withheld.items() and after.items() <= before.items()
                removed = before.keys()-after.keys()
                assert removed == withheld.keys()-prior.keys()
                yield dict(scene=scene, case=name, crf=crf, eligible_ids=len(truth),
                           correct_ids=len(after.keys() & truth), wrong_ids=len(after.keys()-truth),
                           lost_ids=len(removed & truth), removed_wrong=len(removed-truth))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('old', 'cli', 'ffmpeg', 'output'):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new filename')
    tools = [path.resolve(strict=True) for path in (args.old, args.cli, args.ffmpeg)]
    with TemporaryDirectory() as folder:
        rows = list(run_cases(*tools, Path(folder)))
    assert len(rows) == 30
    with args.output.open('x') as out:
        json.dump(rows, out, indent=2)
        out.write('\n')
    for case in sorted({row['case'] for row in rows}):
        print(case, {key: sum(r[key] for r in rows if r['case'] == case)
                     for key in ('eligible_ids', 'correct_ids', 'wrong_ids', 'lost_ids', 'removed_wrong')})
