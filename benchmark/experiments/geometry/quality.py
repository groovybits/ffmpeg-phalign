# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify graph metrics on the original pictures selected by the regional CLI."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
import compare
import media as m
import transport as ts
from experiments.normalize.downstream import metrics


def verify(src, root, case, cli, ff):
    _, height, _, width, _ = case
    size = width * height * 3 // 2
    geometry = f'{width}x{height}'
    paths = [root/'a.ts', root/'b.ts']
    for k, path in enumerate(paths):
        ts.encode(src, path, case, bool(k))
    result = compare._invoke([cli, *compare.FLAGS, '--regional-recovery', *paths],
                             env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
    pairs = json.loads(result.stdout)['pairs']
    m.ensure(pairs, 'Empty geometry comparison')
    raw = [root/'a.yuv', root/'b.yuv']
    for k, path in enumerate(paths):
        output = compare._invoke([ff, '-nostdin', '-v', 'error', *ts.INPUT, path,
                                  '-map', '0:v:0', '-pix_fmt', '+yuv420p', *ts.RAW, '-']).stdout
        count = ts.N - (ts.STOP-ts.START if k else 0)
        m.ensure(len(output) == count*size, 'Unexpected decoded byte count')
        with raw[k].open('xb') as f:
            for pair in pairs:
                i = pair[k]
                m.ensure(0 <= i < count, 'Invalid frame index')
                f.write(output[i*size:(i+1)*size])
    direct = root/'direct'
    direct.mkdir()
    actual = metrics(ff, root, paths, True, geometry)
    expected = metrics(ff, direct, raw, False, geometry)
    m.ensure(actual == expected and all(len(t) == len(pairs) for t in actual),
             geometry+' downstream regression')
    print(geometry, len(pairs), 'PSNR, SSIM and VMAF NEG per-frame records agree')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidate', type=Path, nargs=2, required=True, metavar=('CLI','FFMPEG'))
    p.add_argument('--cache', type=Path)
    p.add_argument('--offline', action='store_true')
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    m.ensure(args.floor_gib >= 0, 'Invalid disk reserve')
    floor = args.floor_gib * 2**30
    cli, ff = [f.resolve(strict=True) for f in args.candidate]
    with TemporaryDirectory() as td:
        tmp = Path(td)
        src = m.source(bench.BY_ID['bus'], args.cache, tmp, args.offline, floor).resolve()
        for case in (ts.CASES[2], ('pal_crop',576,704,704,'16:9')):
            m.room(tmp, floor)
            with TemporaryDirectory(dir=tmp) as folder:
                verify(src, Path(folder), case, cli, ff)


if __name__ == '__main__':
    main()
