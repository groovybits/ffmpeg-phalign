"""Exercise offline motion evidence on small moving subjects and weak edits."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_compound import native
from test_cut_boundary import encode
from test_gap_orders import new_cases, probe
from test_phase_window import SCALE
from test_regions import HERE
from test_repeated_detail import hard_cases
from test_replays import FLAGS, check, decode, run


def needle():
    """A narrow striped pointer sweeps over a static, mottled card."""
    y, x = np.indices((144, 256))
    grid = np.random.default_rng(6623).integers(0, 100, (36, 64))[y//4, x//4]
    frames = []
    for t in range(128):
        u = x - 34 - t
        v = y - 62 - round(13*np.cos(t/13))
        inside = (abs(u+v//3) <= 2) & (abs(v) <= 9)
        flag = inside & (v < 0)
        lum = np.where(inside, np.where(flag, 220, 36), 51 + grid)
        cb = np.where(inside, np.where(flag, 79, 180), 105 + grid//4)
        cr = np.where(inside, np.where(flag, 187, 73), 156 - grid//3)
        frames.append(np.concatenate([lum.ravel(), cb[::2, ::2].ravel(),
                                      cr[::2, ::2].ravel()]))
    return np.asarray(frames, dtype='u1')


def samples():
    for item in new_cases():
        if item[0] == 'shuttle':
            yield item
    for name, a, b, left, right in hard_cases():
        for q in (0, 28):
            yield 'slow', name[5:], q, a, b, left, right
    src = needle()
    ids = list(range(0, 128, 2))
    lookup = {bytes(p): i for i, p in enumerate(src)}
    assert len(lookup) == 128
    for name in ('intact', 'opposite', 'pulse5', 'blend5', 'blend25'):
        right = ids.copy()
        b = src[ids]
        for k in range(19, 27):
            if name == 'opposite':
                right[k] += 1
                b[k] = src[right[k]]
            elif name.startswith('blend') or (name == 'pulse5' and k == 22):
                w = 25 if name == 'blend25' else 5
                b[k] = ((100-w)*b[k].astype(int) + w*src[ids[k]+1].astype(int)+50)//100
                right[k] = None
        assert [lookup.get(bytes(p)) for p in b] == right
        for q in (28, 39):
            yield 'needle', name, q, src[ids], b, ids, right


def fine(path):
    raw = run(['ffmpeg', '-v', 'error', '-nostdin', '-threads', '1', '-filter_threads', '1',
               '-i', path, '-vf', SCALE.replace('32:32', '128:72'), '-threads', '1',
               '-pix_fmt', 'gray', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-']).stdout
    return np.frombuffer(raw, 'u1').reshape(-1, 3, 72, 128)


def assess(binary, a, b, points):
    def votes(x, y, pairs):
        data = b''.join(row[k-1:k+2].tobytes() for i, j in pairs for row, k in [(x, i), (y, j)])
        out = run([binary, str(x.shape[-1])], data).stdout
        return [list(map(int, line.split())) for line in out.splitlines()]
    rows = votes(a, b, points)
    assert len(rows) == len(points) and all(len(row) == 14 for row in rows)
    assert rows == votes(b, a, [(j, i) for i, j in points])
    return rows


def trial(args, sample, clean):
    scene, name, crf, a, b, left, right = sample
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root/'a.mkv', root/'b.mkv']
        data = [encode(p, arr, q, Fraction(30000, 1001))
                for p, arr, q in zip(paths, (a, b), (22 if crf else 0, crf))]
        raw = list(map(decode, paths))
        small = [np.frombuffer(b''.join(row), 'u1').reshape(-1, 3, 32, 32) for row, _ in data]
        large = list(map(fine, paths))
        for d in (1, -1):
            report = json.loads(run([args.cli, *FLAGS, '--guard-replays', '--guard-chroma',
                                     *paths[::d]], allowed=(0, 2)).stdout)
            for side, (_, pts) in zip(('left', 'right'), data[::d]):
                assert report[side+'_timing']['pts_us'] == [t*1000 for t in pts]
            dest = root/str(d)
            dest.mkdir()
            check(args.ff, paths[::d], report, raw[::d], dest, guard_chroma=True)
            current = [p[:2] for p in report['pairs']]
            flags = [dict(report[side+'_gaps']) for side in ('left', 'right')]
            found = probe(*small[::d], current, *flags)
            if d == 1:
                pairs, votes, distances = current, found, report['pairs']
            else:
                assert votes == [[j, i, z] for i, j, z in found]
                assert distances == [[j, i, z] for i, j, z in report['pairs']]
        # Fixed inspection band includes the bad anchor at 20 and pulse at 22.
        # Distinguish these forced comparisons from real gap suggestions.
        points = sorted({(k, k) for k in range(18, 28)} |
                        {(i, j) for i, j, stage in votes if stage >= 2})
        low = assess(args.probe, *small, points)
        high = assess(args.probe, *large, points)
        native_pairs = native(args.ff, *paths)
        # Only the evaluation has access to the clean delivery encode.
        grids = (raw[1], small[1], large[1])
        if name in ('intact', 'control'):
            clean[scene, crf] = grids
        differences = [[i for i, (x, y) in enumerate(zip(base, altered, strict=True))
                        if not np.array_equal(x, y)]
                       for base, altered in zip(clean[scene, crf], grids)]
        return dict(scene=scene, case=name, crf=crf, left=left, right=right,
                    guarded=pairs, native=native_pairs, votes=votes, changed=differences,
                    evidence=[[i, j, u, v] for (i, j), u, v in zip(points, low, high)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe', 'output'):
        parser.add_argument(key, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a new output')
    prior = json.loads((HERE/'gap-orders.json').read_text())['fresh']
    rows, clean = [], {}
    for sample in samples():
        result = trial(args, sample, clean)
        if result['scene'] == 'shuttle':
            assert all(result[k] == v for k, v in prior[len(rows)].items())
        rows.append(result)
    assert len(rows) == 30
    with args.output.open('x') as f:
        json.dump(rows, f, separators=(',', ':'))
        f.write('\n')


if __name__ == '__main__':
    main()
