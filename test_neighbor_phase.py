"""Probe the center of existing 2:1 maps using fast-stream neighbors."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_compound import native
from test_cut_boundary import encode
from test_gap_trace import check_filter, challenges, fresh, more
from test_patch_motion import fine
from test_repeated_detail import second_target
from test_replays import FLAGS, decode, moving, run


HERE = Path(__file__).resolve().parent
FIXED = ('half_rate', 'alternate', 'half_pulse', 'half_run', 'retimed')


def fixed():
    for source in (fresh, more, challenges):
        for item in source():
            if item[1] in FIXED:
                yield item


def fan():
    """Two unequal blades over a low contrast field. A partial rotation repeats."""
    y, x = np.indices((144, 256))
    base = np.random.default_rng(8176).integers(65, 115, (24, 32))[y//6, x//8]
    result = []
    for t in range(80):
        theta = -0.137*t
        u = (x-90)*np.cos(theta)+(y-65)*np.sin(theta)
        v = (x-90)*np.sin(theta)-(y-65)*np.cos(theta)
        blade = (abs(v) <= 6) & (u >= -42) & (u <= 51)
        lum = np.where(blade, np.where(v > 0, 211, 37), base)
        cb = np.where(blade, np.where(u > 0, 90, 164), 130)
        cr = np.where(blade, np.where(u > 0, 201, 45), 124)
        result.append(np.concatenate((lum.ravel(), cb[::2, ::2].ravel(), cr[::2, ::2].ravel())))
    return np.asarray(result, dtype='u1')


def held_out():
    for scene, a in [('fan', fan()), ('pan', moving(1707, 80)),
                     ('diamond', second_target()[10:90])]:
        source = {bytes(p): k for k, p in enumerate(a)}
        assert len(source) == 80
        for q in (25, 36):
            for phase in (0, 1):
                path = list(range(phase, 80, 2))
                name = 'odd' if phase else 'even'
                for changed in (False, True):
                    b = a[path]
                    right = path.copy()
                    if changed:
                        for j in [10, *range(18, 25)]:
                            neighbor = path[j]+(1 if (j == 10) == (phase == 0) else -1)
                            b[j] = (95*b[j].astype(int)+5*a[neighbor].astype(int)+50)//100
                            right[j] = None
                    assert [source.get(bytes(p)) for p in b] == right
                    yield (scene, name + ('_mix' if changed else ''), q, a, b,
                           list(range(80)), right)


def tails():
    for scene, case, q, a, b, left, right in held_out():
        if scene == 'pan' and q == 25:
            yield 'intra', case, q, a, b, left, right


def extra():
    for seed, q, lo, hi in [(4491, 24, 11, 20), (7406, 34, 15, 26)]:
        a = moving(seed, 80)
        source = {bytes(p): k for k, p in enumerate(a)}
        assert len(source) == len(a)
        for phase in (0, 1):
            path = list(range(phase, 80, 2))
            direction = 1 if phase == 0 else -1
            name = 'odd' if phase else 'even'
            for changed in (False, True):
                b = a[path]
                right = path.copy()
                if changed:
                    for j in [*range(lo, hi), 31]:
                        neighbor = path[j]+(-direction if j == 31 else direction)
                        b[j] = (95*b[j].astype(int)+5*a[neighbor].astype(int)+50)//100
                        right[j] = None
                assert [source.get(bytes(p)) for p in b] == right
                yield ('pan'+str(seed), name + ('_mix' if changed else ''), q, a, b,
                       list(range(80)), right)


def prepare(root, name, frames, q, stride, intra=False):
    path = root/(name+'.mkv')
    grid, ticks = encode(path, frames, q, Fraction(30000, 1001*stride), intra=intra)
    return (path, [k*1000 for k in ticks], decode(path),
            np.frombuffer(b''.join(grid), 'u1').reshape(-1, 3, 32, 32), fine(path))


def read_maps(args, root, streams):
    paths, times, raw = [list(values) for values in list(zip(*streams))[:3]]
    opts = [args.cli, *FLAGS, '--guard-replays', '--guard-chroma', '--scenes', '--trace-gaps']
    for d in (1, -1):
        data = json.loads(run([*opts, *paths[::d]], allowed=(0, 2)).stdout)
        assert [data[k+'_timing']['pts_us'] for k in ('left', 'right')] == times[::d]
        check_filter(args.ff, paths[::d], data, raw[::d], root/str(d), True)
        assert data['gap_hints']['scored'] is False
        if d == 1:
            pairs, hints = data['pairs'], data['gap_hints']['rows']
        else:
            assert pairs == [[j, i, z] for i, j, z in data['pairs']]
            assert hints == [[j, i, z, t, peer, scope, v, u, n, *rest]
                             for i, j, z, t, peer, scope, u, v, n, *rest in data['gap_hints']['rows']]
    return pairs, hints, native(args.ff, *paths)


def videos(args, items):
    old = {(r['scene'], r['case'], r['crf']): r for r in
           json.loads((HERE/'gap-trace.json').read_text()) if r['case'] in FIXED}
    with TemporaryDirectory() as d:
        root = Path(d)
        cache = {}
        for k, (scene, case, q, a, b, left, right) in enumerate(items):
            folder = root/str(k)
            folder.mkdir()
            if scene not in cache:
                cache[scene] = prepare(root, scene, a, 22, 1)
            x = cache[scene]
            y = prepare(folder, 'candidate', b, q, 2, scene == 'intra')
            p, h, n = read_maps(args, folder, (x, y))
            row = dict(scene=scene, case=case, crf=q, left=left, right=right,
                       pairs=p, hints=h, native=n)
            if case in FIXED:
                assert row == old[scene, case, q]
            yield row, x, y


def positions(pts, path):
    """Observe neighboring 2:1 spans on actual clocks. No gap filling."""
    a, b = pts
    assert all(all(u < v for u, v in zip(t, t[1:])) for t in pts)
    path = set(path)
    for i, j in sorted(path):
        if 0 < i < len(a)-1 and any(
            (i+2*k, j+k) in path and abs((a[i+2*k]-a[i])-(b[j+k]-b[j])) <= 2000
            for k in (-1, 1)
        ):
            yield i, j


def measure(probe, x, y, points):
    def direction(fast_first):
        def pack(i, j):
            a = x[i-1:i+2].tobytes()
            b = y[j].tobytes()
            return a+b if fast_first else b+a

        data = b''.join(pack(i, j) for i, j in points)
        args = [probe, str(x.shape[-1]), 'fast' if fast_first else 'slow']
        return [list(map(int, line.split())) for line in run(args, data).stdout.splitlines()]

    forward = direction(True)
    assert len(forward) == len(points) and forward == direction(False)
    return forward


def observe(probe, row, x, y):
    path = [(i, j) for key in ('pairs', 'hints') for i, j, *_ in row[key]]
    points = list(positions((x[1], y[1]), path))
    small, fine_grid = [measure(probe, x[k], y[k], points) for k in (3, 4)]
    return [[i, j, *lo, *hi] for (i, j), lo, hi in zip(points, small, fine_grid, strict=True)]


def interiors(probe, row, evidence):
    results = {}
    for key in ('pairs', 'hints'):
        mask = {(i, j) for i, j, *_ in row[key]}
        values = ''.join(f'{i} {j} {f} {s}\n' for i, j, f, s, *_ in evidence if (i, j) in mask)
        lines = run([probe, '--series'], values.encode()).stdout.splitlines()
        results[key] = [list(map(int, line.split())) for line in lines]
    return results


def report(probe, streams):
    controls = {}
    for row, x, y in streams:
        # No edit labels, counterpart encode or original source pixels enter the probe.
        evidence = observe(probe, row, x, y)
        alerts = interiors(probe, row, evidence)
        name = row['case']
        if name == 'retimed':
            assert not evidence
        label = (row['scene'], row['crf'], name.removesuffix('_mix'))
        if name in ('half_pulse', 'half_run'):
            label = (*label[:2], 'half_rate')
        if name in ('odd', 'even', 'half_rate'):
            controls[label] = y[2]
        changed = None
        if name.endswith('_mix') or name in ('half_pulse', 'half_run'):
            changed = [int(np.count_nonzero(np.frombuffer(u, 'u1') != np.frombuffer(v, 'u1')))
                       for u, v in zip(controls[label], y[2], strict=True)]
        yield dict(**row, evidence=evidence, alerts=alerts, changed_bytes=changed)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('cli', 'ff', 'probe', 'output'):
        p.add_argument(name, type=lambda v: Path(v).resolve())
    args = p.parse_args()
    if not __debug__ or args.output.exists():
        p.error('Enable assertions and choose a new file')
    items = (item for group in (fixed, held_out, tails, extra) for item in group())
    rows = list(report(args.probe, videos(args, items)))
    assert len(rows) == 60
    with args.output.open('x') as out:
        json.dump(rows, out, separators=(',', ':'))
        out.write('\n')


if __name__ == '__main__':
    main()
