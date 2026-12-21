"""Compare regional fingerprints on ambiguous frames. Never merge them into the scored map."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_cut_boundary import encode
from test_replays import check, decode, labels, run, FLAGS
from test_tail_probe import probe
from test_two_clocks import dial, source, variants

HERE = Path(__file__).resolve().parent
NAMES = ('whole64', 'whole256', 'halves', 'quadrants', 'broadcast', 'motion', 'cascade',
         'phase', 'anchored')


def fresh(name, seed=829):
    """A small subject crosses the center lines, or a corner box and crawl update."""
    y, x = np.indices((144, 256))
    cells = np.random.default_rng(seed).integers(0, 128, (18, 32))
    pictures = []
    for t in range(128):
        k = t//2
        if name == 'crossing':
            field = cells[y//8, x//8]
            dx, dy = x-25-(13*t//8), y-72-(34*np.sin(t*.079)).round()
            panel = abs(dx)+abs(dy) < 11
            graphic = 211-151*(dx < dy)
        else:
            field = cells[(y+k)//8 % 18, (x+2*k)//8 % 32]
            badge = (x >= 192) & (y < 36)
            panel = badge | (y >= 116)
            graphic = np.where(badge, 48+173*((x-192)//8 == t//16)
                               +12*((y//2) == (t % 16)),
                               49+146*((x+3*t+2*y) % 41 < 14))
        lum = np.where(panel, graphic, 49+field)
        cb = np.where(panel, 86+graphic//3, 93+field//2)[::2, ::2]
        cr = np.where(panel, 166-graphic//4, 169-field//2)[::2, ::2]
        pictures.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    result = np.asarray(pictures, dtype='u1')
    assert len(set(map(bytes, result))) == 128
    return result


def sweep():
    """Additional scene for confirmation after choosing the temporal checks."""
    y, x = np.indices((144, 256))
    cells = np.random.default_rng(485).integers(0, 95, (24, 32))
    dx, dy = x-117, y-67
    pictures = []
    for tick in range(128):
        theta = 2*np.pi*tick/128
        ray = ((dx*dx+dy*dy < 55**2) & (dx*np.cos(theta)+dy*np.sin(theta) > 0)
               & (abs(dy*np.cos(theta)-dx*np.sin(theta)) < 2))
        texture = cells[y//6, x//8]
        lum = np.where(ray, 226, 66+texture)
        cb = np.where(ray, 74, 112+texture//3)[::2, ::2]
        cr = np.where(ray, 174, 152-texture//3)[::2, ::2]
        pictures.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    return np.asarray(pictures, dtype='u1')


def inputs():
    for scene in ('strip', 'badge', 'quiet', 'dial', 'crossing', 'score'):
        src = (fresh(scene) if scene in ('crossing', 'score') else
               dial() if scene == 'dial' else source(scene))
        left = list(range(0, 128, 2))
        lookup = {bytes(p): i for i, p in enumerate(src)}
        assert len(lookup) == 128
        for case, target, ids in variants(src):
            assert [lookup.get(bytes(p)) for p in target] == ids
            for crf in (28, 39):
                yield scene, case, crf, src[::2], target, left, ids
    other = fresh('score', 317)[::2]
    score = fresh('score')[::2]
    assert set(map(bytes, score)).isdisjoint(map(bytes, other))
    solid = np.full((64, 256*144*3//2), 128, dtype='u1')
    solid[:, :256*144] = np.repeat([16, 119, 235, 16], 16)[:, None]
    repeated = np.repeat([0, 1, 2, 0], 16).tolist()
    for crf in (28, 39):
        yield 'score', 'other_program', crf, score, other, left, list(range(128, 192))
        yield 'solid', 'holds', crf, solid, solid, repeated, repeated

    src = sweep()
    lookup = {bytes(p): i for i, p in enumerate(src)}
    assert len(lookup) == 128
    for case, target, ids in variants(src):
        assert [lookup.get(bytes(p)) for p in target] == ids
        for crf in (28, 39):
            yield 'sweep', case, crf, src[::2], target, left, ids


def trial(args, scene, case, crf, src, target, left, right, runner=probe, compare_native=None):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [root/'a.mkv', root/'b.mkv']
        parts = [encode(p, pic, q, Fraction(30000, 1001))
                 for p, pic, q in zip(paths, (src, target), (22, crf))]
        raw = list(map(decode, paths))
        for direction in (1, -1):
            files, blocks = paths[::direction], parts[::direction]
            report = json.loads(run([args.cli, *FLAGS, '--guard-replays', *files],
                                    allowed=(0, 2)).stdout)
            assert report['settings']['guard_replays']
            for key, (_, pts) in zip(('left', 'right'), blocks):
                assert report[key+'_timing']['pts_us'] == [t*1000 for t in pts]
            check(args.ff, files, report, raw[::direction], root)
            for n in ('ref.yuv', 'test.yuv'):
                (root/n).unlink()
            pairs, votes = runner(args.probe, blocks[0][0], blocks[1][0])
            assert pairs == report['pairs']
            if direction == 1:
                forward = pairs, votes
            else:
                for actual, other in zip(forward, [pairs, votes]):
                    assert actual == sorted([j, i, d] for i, j, d in other)
        result = dict(scene=scene, case=case, crf=crf, left=left, right=right,
                      shared=[p[:2] for p in forward[0]], votes=forward[1])
        if compare_native is not None:
            result['native'] = compare_native(args.ff, *paths)
        return result


def methods(row):
    methods = {key: {(i, j) for i, j, mask in row['votes'] if mask & (1 << k)}
               for k, key in enumerate(NAMES)}
    assert methods['whole64'] <= methods['cascade']
    methods['ties'] = methods['cascade'] - methods['whole64']
    methods['motion_run'] = {(i, j) for i, j in methods['motion']
                             if (i-1, j-1) in methods['motion'] and (i+1, j+1) in methods['motion']}
    assert methods['anchored'] <= methods['phase'] <= methods['motion_run']
    return methods


def summarize(rows):
    counts = Counter()
    for r in rows:
        good, copies = labels(r['left'], r['right'])
        base = set(map(tuple, r['shared']))
        counts.update(trials=1, eligible=len(good), missed=len(good-base))
        for key, pairs in dict(shared=base, **methods(r)).items():
            if key != 'shared':
                assert not base & pairs
            counts[key+'_correct'] += len(pairs & good)
            counts[key+'_repeat'] += len(pairs & copies)
            counts[key+'_wrong'] += len(pairs-good-copies)
    return dict(sorted(counts.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe', 'output'):
        parser.add_argument(key, type=lambda s: Path(s).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output file')
    prior = json.loads((HERE/'two-clocks.json').read_text())['rows']
    rows = []
    for item in inputs():
        row = trial(args, *item)
        if len(rows) < 56:
            assert all(row[k] == prior[len(rows)][k] for k in row if k != 'votes')
        rows.append(row)
    assert len(rows) == 102
    groups = dict(prior=rows[:56], fresh=rows[56:84], controls=rows[84:88], confirm=rows[88:])
    totals = {k: summarize(v) for k, v in groups.items()}
    with args.output.open('x') as f:
        json.dump(dict(totals=totals, rows=rows), f, separators=(',', ':'))
        f.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
