"""Reproduce timing hints without adding any of them to the scored timeline."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np

from test_cut_boundary import encode
from test_patch_motion import HERE, needle, samples
from test_replays import FLAGS, SIZE, decode, moving, run
from test_compound import native


def pendulum():
    """A split vane rotates over stationary irregular detail."""
    y, x = np.indices((144, 256))
    rng = np.random.default_rng(16481)
    base = rng.integers(50, 150, (18, 32))[y//8, x//8]
    frames = []
    for k in range(144):
        a = k*.089
        u = (x-122)*np.cos(a) + (y-72)*np.sin(a)
        v = (y-72)*np.cos(a) - (x-122)*np.sin(a)
        vane = (abs(v) < 4) & (u > 0) & (u <= 60)
        lum = np.where(vane, np.where(v < 0, 211, 32), base)
        cb = np.where(vane, 68, 100 + base//5)
        cr = np.where(vane, 189, 147 - base//6)
        frames.append(np.concatenate([lum.ravel(), cb[::2, ::2].ravel(),
                                      cr[::2, ::2].ravel()]))
    data = np.asarray(frames, dtype='u1')
    assert len(set(map(bytes, data))) == len(data)
    return data


def fresh():
    src = pendulum()
    ids = list(range(0, len(src), 2))
    cases = [('intact', ids), ('other_ticks', list(range(1, 144, 2))),
             ('trim_drop', ids[7:31]+ids[34:]), ('hold', ids[:31]+[60]*3+ids[31:]),
             ('pulse', ids), ('run', ids), ('half_rate', ids[::2])]
    for case, path in cases:
        right = path.copy()
        b = src[path]
        for i in ([29] if case == 'pulse' else range(22, 42) if case == 'run' else []):
            b[i] = (95*b[i].astype(int)+5*src[right[i]+1].astype(int)+50)//100
            right[i] = None
        lookup = {bytes(p): k for k, p in enumerate(src)}
        assert [lookup.get(bytes(p)) for p in b] == right
        for q in (26, 37):
            yield 'pendulum', case, q, src[::2], b, ids, right
    a = src[::2]
    prefix = moving(3011, 112)
    assert set(map(bytes, prefix)).isdisjoint(map(bytes, src))
    assert len(set(map(bytes, prefix))) == len(prefix)
    titles = list(range(144, 256))
    for q in (26, 37):
        for case, extra, labels in [('insert', prefix, titles),
                                    ('replay', np.vstack([a, prefix]), ids+titles)]:
            yield 'cuts', case, q, a, np.vstack([extra, a]), ids, labels+ids
        yield 'cuts', 'unrelated', q, a, prefix, ids, titles


DOUBLE = ('half_rate', 'alternate', 'off_grid', 'off_grid_late', 'retimed',
          'half_pulse', 'half_run')


def more():
    for scene, src in [('pendulum', pendulum()), ('panels', moving(9059, 144))]:
        assert len(set(map(bytes, src))) == 144
        ids = list(range(0, 144, 2))
        for q in (26, 37):
            for case, offset in [('half_rate', 0), ('alternate', 2),
                                 ('off_grid', 1), ('off_grid_late', 3), ('retimed', None)]:
                if case == 'half_rate' and scene == 'pendulum':
                    continue  # Already covered by fresh().
                right = ids if offset is None else list(range(offset, 144, 4))
                yield scene, case, q, src[ids], src[right], ids, right
    blocks = [moving(seed, 36) for seed in (8041, 8042, 8043)]
    src = np.vstack(blocks)
    assert len(set(map(bytes, src))) == 108
    ids = list(range(108))
    swapped = ids[36:72]+ids[:36]+ids[72:]
    for q in (26, 37):
        yield 'cuts', 'swap', q, src, src[swapped], ids, swapped


def challenges():
    # Freeze the sampling rule before testing weak mixtures and a third subject.
    ids = list(range(0, 144, 2))
    for scene, src in [('pendulum', pendulum()), ('panels', moving(9059, 144))]:
        source = {bytes(frame): i for i, frame in enumerate(src)}
        for q in (26, 37):
            for case, changed in [('half_pulse', [16]), ('half_run', range(12, 22))]:
                right = ids[::2]
                b = src[right]
                for j in changed:
                    b[j] = (95*b[j].astype(int)+5*src[right[j]+1].astype(int)+50)//100
                    right[j] = None
                assert [source.get(bytes(frame)) for frame in b] == right
                yield scene, case, q, src[ids], b, ids, right
    src = needle()
    ids = list(range(0, 128, 2))
    for q in (28, 39):
        for case, offset in [('half_rate', 0), ('alternate', 2),
                             ('off_grid', 1), ('off_grid_late', 3)]:
            right = list(range(offset, 128, 4))
            yield 'needle', case, q, src[ids], src[right], ids, right


def check_filter(ff, paths, data, raw, dest, enabled):
    dest.mkdir()
    command = [ff, '-nostdin', '-nostats', '-xerror', '-v', 'info']
    for path in paths:
        command += ['-threads', '1', '-i', path]
    graph = ('[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1:'
             f'guard_replays=1:guard_chroma=1:scenes=1:trace_gaps={int(enabled)}[r][c]')
    command += ['-filter_complex', graph]
    for label in ('r', 'c'):
        command += ['-map', '['+label+']', '-threads', '1', '-fps_mode', 'passthrough',
                    '-c:v', 'rawvideo', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', dest/label]
    log = run(command).stderr.decode()
    pts = [data[side+'_timing']['pts_us'] for side in ('left', 'right')]
    pairs = re.findall(r'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                       r'reference_pts=(-?\d+) candidate_pts=(-?\d+) steps=(\d+),(\d+),(\d+)', log)
    assert len(pairs) == len(data['pairs'])
    for k, row in enumerate(pairs):
        index, i, j, bits, l, r, *steps = map(int, row)
        assert index == k and [i, j, bits] == data['pairs'][k]
        assert steps == data['matched_steps'][k]
        assert [l*1000, r*1000] == [pts[0][i], pts[1][j]]
    for lane, name in enumerate(('r', 'c')):
        with (dest/name).open('rb') as f:
            for pair in data['pairs']:
                assert f.read(SIZE) == raw[lane][pair[lane]]
            assert not f.read(1)
    if not enabled:
        assert 'gap_hint' not in log
        return
    hints = data['gap_hints']
    assert hints['scored'] is False
    records = re.findall(r'gap_hint reference=(\d+) candidate=(\d+) distance=(\d+) tier=(\d+) '
                         r'scene_peer=(\d+) scope=(\d+) steps=(\d+),(\d+),(\d+) '
                         r'phase_milli=(\d+) center_sad=(\d+) ring_sad=(\d+) '
                         r'reference_pts=(-?\d+) candidate_pts=(-?\d+) scored=0', log)
    assert re.findall(r'gap_hints=(\d+) scored=0', log) == [str(len(hints['rows']))]
    for values, observed in zip(hints['rows'], records, strict=True):
        i, j = values[:2]
        assert list(map(int, observed)) == values + [pts[0][i]//1000, pts[1][j]//1000]


def trial(args, item, prior):
    scene, case, q, a, b, left, right = item
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root/'a.mkv', root/'b.mkv']
        times, raw = [], []
        for path, frames, level, stride in zip(paths, (a, b), (22 if q else 0, q),
                                               (1, 2 if case in DOUBLE else 1)):
            _, ticks = encode(path, frames, level, Fraction(30000, 1001*stride))
            times.append([k*1000 for k in ticks])
            raw.append(decode(path))
        opts = [args.cli, *FLAGS, '--guard-replays', '--guard-chroma', '--scenes']
        for d in (1, -1):
            control = run([*opts, *paths[::d]], allowed=(0, 2))
            test = run([*opts, '--trace-gaps', *paths[::d]], allowed=(0, 2))
            assert test.returncode == control.returncode
            if args.baseline:
                old = run([args.baseline.resolve(), *opts[1:], *paths[::d]], allowed=(0, 2))
                assert old.returncode == control.returncode
                assert json.loads(old.stdout) == json.loads(control.stdout)
            data = json.loads(test.stdout)
            assert [data[k+'_timing']['pts_us'] for k in ('left', 'right')] == times[::d]
            for enabled in (True, False):
                if enabled or d == 1:
                    check_filter(args.ff, paths[::d], data, raw[::d], root/f'{d}-{enabled}', enabled)
            hints = data.pop('gap_hints')['rows']
            assert data == json.loads(control.stdout)
            if d == 1:
                forward, pairs = hints, data['pairs']
            else:
                assert pairs == [[j, i, z] for i, j, z in data['pairs']]
                assert forward == [[j, i, z, t, linked, scope, v, u, count, *rest]
                                   for i, j, z, t, linked, scope, u, v, count, *rest in hints]
        baseline = native(args.ff, *paths)
        if prior is not None:
            assert [scene, case, q, left, right, [r[:2] for r in pairs], baseline] == [
                prior[k] for k in ('scene', 'case', 'crf', 'left', 'right', 'guarded', 'native')]
        return dict(scene=scene, case=case, crf=q, left=left, right=right,
                    pairs=pairs, native=baseline, hints=forward)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, help='optional bridge.10 executable')
    for name in ('cli', 'ff', 'output'):
        parser.add_argument(name, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a new output file')
    old = json.loads((HERE/'patch-motion.json').read_text())
    rows = []
    for item, prior in zip(samples(), old, strict=True):
        rows.append(trial(args, item, prior))
    for item in fresh():
        rows.append(trial(args, item, None))
    for item in more():
        rows.append(trial(args, item, None))
    for item in challenges():
        rows.append(trial(args, item, None))
    assert len(rows) == 86
    with args.output.open('x') as f:
        json.dump(rows, f, separators=(',', ':'))
        f.write('\n')


if __name__ == '__main__':
    main()
