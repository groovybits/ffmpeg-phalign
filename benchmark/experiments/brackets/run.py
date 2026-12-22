# SPDX-License-Identifier: LGPL-2.1-or-later
"""Probe isolated holes with paired clean and deliberately mixed pictures."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from experiments.program.challenge import measure, test
from media import ensure, room
from transport import encode
import compare


def targets(row):
    pairs = set(map(tuple, row['pairs']))
    return sorted((i+1, j+1) for i, j in pairs
                  if (i+2, j+2) in pairs and (i+1, j+1) not in pairs)


def changed(tmp, src, start, title, geometry, targets, dose):
    header, frames = test.pictures(test.window(src, tmp/'source.y4m', start))
    alter = {i for i, _ in targets}
    path = tmp/'b.ts'
    raw = tmp/'variant.y4m'
    with raw.open('xb') as f:
        f.write(header)
        for i, original in enumerate(frames):
            picture = original
            if i in alter:
                donor = i + (1 if dose > 0 else -1)
                ensure(donor not in alter and not 21 <= donor < 26, 'Invalid donor')
                a, b = [np.frombuffer(frames[t], np.uint8).astype(np.int32) for t in (i, donor)]
                picture = ((a*(100-abs(dose)) + b*abs(dose) + 50)//100).astype(np.uint8).tobytes()
                ensure(original[:220*352] != picture[:220*352], title+' invisible mix')
            f.write(b'FRAME\n' + test.stamp(picture, i, 'different', 1))
    case = ('ntsc_crop_both' if geometry == 'same' else 'ntsc_crop', 480, 704, 704, '4:3')
    return path, encode(raw, path, case, True)


def decode(ff, path, n):
    out = compare._invoke([ff, '-v', 'error', '-nostdin', *test.ts.INPUT, path,
                           '-map', '0:v:0', '-pix_fmt', '+yuv420p', *test.ts.RAW, '-']).stdout
    return np.frombuffer(out, np.uint8).reshape(n, 720, 704)


def cells(frames, crop=False):
    # This diagnostic knows the fixture geometry. The actual matcher does not.
    y = frames[:, :360, :]
    if crop:
        x = np.arange(704)
        at = (x + .5)*704/720 + 8*704/720 - .5
        pos = np.floor(at).astype(int)
        frac = at - pos
        y = np.floor(y[:, :, pos]*(1-frac) + y[:, :, pos+1]*frac + .5)
    return y.reshape(len(y), 90, 4, 176, 4).mean(axis=(2,4))


def project(a, b):
    # Same measurement on the center residual and the residual after
    # subtracting the average at the two anchors. Each half votes separately.
    center = (a+b)/2
    diff = b-a
    evidence = []
    for side in (slice(0,88), slice(88,176)):
        for t in (0,2):
            motion = (center[t]-center[1])[:,side]
            mask = np.abs(motion) >= 16
            signal = motion[mask]
            raw = diff[1][:,side][mask]
            local = raw - .5*(diff[0]+diff[2])[:,side][mask]
            def ppm(d):
                return int(round(1e6 * float(signal @ d) / float(signal @ signal))) if len(signal) else None
            evidence.append([len(signal), ppm(raw), ppm(local)])
    return evidence


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build', nargs=2, required=True, type=Path, metavar=('CLI', 'FFMPEG'))
    ap.add_argument('--cache', required=True, type=Path)
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', required=True, type=Path)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    build = [p.resolve(strict=True) for p in args.build]
    floor = args.floor_gib*2**30
    results = []
    with TemporaryDirectory() as top:
        root = Path(top).resolve()
        srcs = {k:test.m.source(test.bench.BY_ID[k], args.cache, root, True, floor).resolve()
                for k in test.STARTS}
        for file, starts in [('candidate.json', test.STARTS), ('candidate-fresh.json', test.FRESH)]:
            rows = json.loads((HERE.parent/'program/v36'/file).read_text())['cases']
            for row in rows:
                spec = geom, title, other, mark = row['name'].split('.')
                if title != other or mark != 'different' or not targets(row):
                    continue
                holes = targets(row)
                room(root, floor)
                with TemporaryDirectory(dir=root) as td:
                    tmp = Path(td)
                    paths, meta, gold, _ = test.assemble(tmp, srcs, spec, starts)
                    ensure([m['sha256'] for m in meta] == row['streams'], 'Control encoder drift')
                    first = [[i-1, i, i+1] for i, _ in holes]
                    second = [[j-1, j, j+1] for _, j in holes]
                    ref = decode(build[1], paths[0], 48)
                    clean = decode(build[1], paths[1], 43)
                    left = [cells(ref[idx], geom=='crop') for idx in first]
                    for dose in (0, -4, 4, -8, 8, -1, 1):
                        room(root, floor)
                        with TemporaryDirectory(dir=tmp) as variant:
                            sub = Path(variant)
                            path, info = (paths[1], meta[1]) if not dose else changed(
                                sub, srcs[title], starts[title], title, geom, holes, dose)
                            truth = gold - set(holes) if dose else gold
                            pairs, _ = measure(sub, build, [paths[0],path], [meta[0],info], truth)
                            if not dose:
                                ensure(sorted(pairs) == list(map(tuple,row['pairs'])), 'Control map drift')
                            b = decode(build[1], path, 43) if dose else clean
                            observations = []
                            for (i,j), a, idx in zip(holes, left, second, strict=True):
                                observations.append(dict(pair=[i,j], identical=bool(np.array_equal(clean[j],b[j])),
                                                         regions=project(a, cells(b[idx]))))
                        rec = dict(file=file, name=row['name'], dose=dose, streams=[meta[0]['sha256'],info['sha256']],
                                   pairs=sorted(pairs), wrong=sorted(pairs-truth), holes=observations)
                        print(file, row['name'], dose, len(pairs), rec['wrong'], flush=True)
                        results.append(rec)
    test.bench.put(args.out,dict(scope='CLI and FFmpeg in both orders, offline projection only', cases=results))


if __name__ == '__main__':
    main()
