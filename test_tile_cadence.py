"""Challenge the tile warning with known source IDs and dropped pictures.

Both streams are encoded at 30 fps. These are changed sampling patterns with
renumbered times. They do not simulate timestamp jitter or clock drift.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from test_tile_motion import scenes, warn
from test_residual import N, Y, encode, matches, tail_scenes


def controls():
    shared = [*scenes('fresh'), *scenes('confirm'), *scenes('detail')]
    shared.extend((name, tail_scenes.scene(name, False)) for name in ('dials', 'slats'))
    ids = np.arange(N)
    for name, src in shared:
        assert len(set(map(bytes, src))) == N
        for pattern, right in (('drop_fifth', ids[ids % 5 != 4]), ('even', ids[::2]),
                               ('gap', ids[(ids < 19) | (ids >= 47)])):
            for crf in (27, 36):
                yield name, src, pattern, right, crf


def luma(path, count):
    data = subprocess.check_output(['ffmpeg','-v','error','-nostdin','-threads','1',
        '-i',path,'-threads','1','-fps_mode','passthrough','-pix_fmt','yuv420p',
        '-f','rawvideo','-'], timeout=60)
    return np.frombuffer(data, np.uint8).reshape(count, Y*3//2)[:,:Y]


def compare(args, case):
    name, src, pattern, right, crf = case
    m = len(right)
    truth = {(int(i), j) for j, i in enumerate(right)}
    with TemporaryDirectory() as folder:
        a, b = Path(folder)/'ref.mkv', Path(folder)/'other.mkv'
        encode(a, src, 23)
        encode(b, src[right], crf)
        pairs = matches(args.cli, args.ff, a, b, N, m)
        x, y = luma(a, N), luma(b, m)
    alerts = []
    for i, j in sorted(pairs):
        if min(i,j) < 3 or i+3 >= N or j+3 >= m:
            continue
        def vote(d):
            u, v = x[i+d-1:i+d+2], y[j+d-1:j+d+2]
            sign = warn(u, v)
            assert sign == -warn(v, u)
            return sign
        k = vote(0)
        if k and all(vote(d) == k for d in (-1, 1, -2, 2)):
            alerts.append(dict(i=i,j=j,correct=(i,j) in truth))
    return dict(scene=name, pattern=pattern, crf=crf, eligible=m,
                correct=len(pairs & truth), wrong=len(pairs-truth), alerts=alerts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('cli', 'ff', 'report'):
        p.add_argument(k, type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh report path')
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda x: compare(args, x), controls()))
    totals = {}
    for pattern in sorted({r['pattern'] for r in rows}):
        sample = [r for r in rows if r['pattern'] == pattern]
        alerts = [item for r in sample for item in r['alerts']]
        totals[pattern] = dict(clips=len(sample), flagged_correct=sum(t['correct'] for t in alerts),
                               flagged_wrong=sum(not t['correct'] for t in alerts))
        for k in ('eligible', 'correct', 'wrong'):
            totals[pattern][k] = sum(r[k] for r in sample)
    with args.report.open('x') as out:
        json.dump(dict(totals=totals, rows=rows), out, indent=2)
        out.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
