# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare independently assembled cut tests with and without station graphics."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

import numpy as np

from check import audit, bench, delta, ensure, m, parser


def cases():
    # These 48-picture windows do not overlap the earlier Bus or Crew cut tests.
    for title, start, height in [('crew', 192, 576), ('akiyo', 96, 480)]:
        for mark in ('plain', 'logo', 'crawl'):
            for mode in ('clean', 'single.20.6.4', 'single.26.-1.8'):
                yield title, start, height, mark, mode


def overlay(src, tmp, start, mark):
    cut = audit.edges.window(src, tmp/'fresh.y4m', start)
    if mark == 'plain':
        return cut
    # A static bug or a horizontally moving test strip. Put it in the
    # common source before the edit so unaltered pairs stay single-source.
    header, frames = audit.geometry.pictures(cut)
    target = tmp/'graphics.y4m'
    pixels = np.array([
        [1,0,0,0,1,1,1,0,1,1,0,0,1,1,1],
        [1,0,0,0,1,0,1,0,1,0,1,0,1,0,0],
        [1,0,0,0,1,1,1,0,1,1,0,0,1,1,1],
        [1,0,0,0,1,0,1,0,1,0,1,0,0,0,1],
        [1,1,1,0,1,0,1,0,1,1,0,0,1,1,1]], dtype=np.uint8)
    word = np.pad(np.repeat(np.repeat(pixels, 3, axis=0), 4, axis=1), ((4,4),(5,5)))
    strip = np.tile(32+190*word, (1,7))
    with target.open('xb') as out:
        out.write(header)
        for t, frame in enumerate(frames):
            raw = bytearray(frame)
            y = np.frombuffer(raw, np.uint8, 352*288).reshape(288,352)
            if mark == 'logo':
                y[12:35,264:334] = strip[:,:70]
            else:
                ensure(mark == 'crawl', 'Unknown graphic')
                left = (t*3) % 70
                y[253:276,:] = strip[:,left:left+352]
            out.write(b'FRAME\n')
            out.write(raw)
    return target


def main():
    ap = parser()
    ap.add_argument('--prior', nargs=2, type=Path, required=True, metavar=('CLI','FFMPEG'))
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    builds = [[p.resolve(strict=True) for p in pair] for pair in [args.prior,args.build]]
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        for title,start,height,mark,mode in cases():
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as td:
                tmp = Path(td)
                src = m.source(bench.BY_ID[title], args.cache, tmp, args.offline, floor)
                marked = overlay(src, tmp, start, mark)
                spec = (f'{title}-{start}-{mark}',height,mode,0,None)
                versions = []
                for build in builds:
                    with TemporaryDirectory(dir=tmp) as work:
                        versions.append(audit.audit(Path(work),build,marked,spec))
            old, row = versions
            removed = delta(old,row)
            result = dict(prior=old, current=row, removed=removed)
            print(json.dumps(result, separators=(',',':')), flush=True)
            rows.append(result)
    bench.put(args.out, dict(scope='CLI and FFmpeg in both orders', cases=rows))


if __name__ == '__main__':
    main()
