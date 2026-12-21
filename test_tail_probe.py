"""Compare timing proposals with edit IDs without inserting them into the frame map."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from test_compound import native
from test_cut_boundary import encode
from test_exposure import edit, holdout_patches
from test_replays import check, decode, labels, run, FLAGS
from test_tail_context import tail_scenes


def new_scene(name):
    """A textured moving panel settles, leaving just a small moving subject."""
    y, x = np.indices((144, 256))
    field = np.random.default_rng(3169).integers(0, 80, (18, 32))
    frames = []
    for t in range(80):
        k = min(t, 55)
        texture = field[(y+3*k)//8 % 18, (x+4*k)//8 % 32]
        if name == 'needle':
            dx, dy = x-130, y-68
            angle = t*.17
            obj = ((dx*dx+dy*dy < 38**2) & (dx*np.cos(angle)+dy*np.sin(angle) > 0)
                   & (abs(dy*np.cos(angle)-dx*np.sin(angle)) < 3))
        elif name == 'crawl':
            obj = (x > 51) & (x < 172) & (y > 99) & (y < 109) & ((x+t*3+2*y) % 47 < 9)
        elif name == 'bounce':
            u, v = 155+2*(t-60), 42+abs(65-t)
            obj = ((x-u)**2+(y-v)**2 < 11**2)
        else:
            raise ValueError(name)
        lum = np.where(obj, 209, 60+texture)
        cb = np.where(obj, 76, 109+texture//3)[::2, ::2]
        cr = np.where(obj, 169, 139-texture//4)[::2, ::2]
        frames.append(np.concatenate([q.ravel() for q in (lum, cb, cr)]))
    src = np.asarray(frames, dtype='u1')
    return src


def variants(src):
    ids = list(range(80))
    yield 'clean', src, ids
    for name, order in [('drop', ids[:74]+ids[76:]), ('hold', ids[:77]+[76]*3),
                        ('late_copy', ids[:73]+ids[60:67]), ('trim', ids[6:])]:
        yield name, src[order], order
    for name, first, stop, weight in [('last5', 79, 80, 5), ('last15', 79, 80, 15),
                                      ('late5', 70, 80, 5), ('late15', 70, 80, 15),
                                      ('restart', 75, 79, 10)]:
        dst = src.copy()
        right = ids.copy()
        if name == 'restart':
            dst, changed = edit(src, 15)
            for j in changed:
                right[j] = None
        for j in range(first, stop):
            dst[j] = ((100-weight)*src[j].astype(int)+weight*src[j-1].astype(int)+50)//100
            right[j] = None
        yield name, dst, right


def inputs():
    for name in ('dials', 'slats'):
        src = tail_scenes.scene(name, False)
        for first in (71, 72):
            for weight in (5, 15):
                dst, changed = edit(src, 15)
                for j in range(first, first+4):
                    dst[j] = ((100-weight)*src[j].astype(int)+weight*src[j-1].astype(int)+50)//100
                    changed.add(j)
                ids = [None if k in changed else k for k in range(80)]
                yield name, f'restart_{first}_{weight}', src, dst, ids, 31
    for name in ('needle', 'crawl', 'bounce'):
        src = new_scene(name)
        for case, dst, ids in variants(src):
            for q in (22, 36):
                yield name, case, src, dst, ids, q

    yield from targeted()


def targeted():
    """Challenge known winning runs, including at the last picture."""
    for name, src, offset, crf, first, last in [
        ('shoal', holdout_patches.render('shoal'), 0, 31, 77, 79),
        ('bounce', new_scene('bounce'), 6, 36, 75, 76),
    ]:
        if name == 'shoal':
            yield name, 'clean', src, src, list(range(80)), crf
        for pattern, start, end in [('single', last, last+1), ('run', first, last+1)]:
            for weight in (1, 2, 5, 10, 15, 25):
                dst = src.copy()
                ids = list(range(80))
                for j in range(start, end):
                    dst[j] = ((100-weight)*src[j].astype(int)+weight*src[j-1].astype(int)+50)//100
                    assert bytes(dst[j]) not in set(map(bytes, src))
                    ids[j] = None
                yield name, f'{pattern}_{weight}', src, dst[offset:], ids[offset:], crf


def probe(binary, a, b):
    data = struct.pack('<HH', len(a), len(b)) + b''.join(a+b)
    row = subprocess.check_output([binary], input=data, timeout=20).decode()
    pairs, proposed = [json.loads(x.replace('(', '[').replace(')', ']')) for x in row.split('|')]
    return pairs, proposed


def trial(args, name, case, src, dst, ids, level):
    lookup = {bytes(p): i for i, p in enumerate(src)}
    assert len(lookup) == len(src) == 80
    assert [lookup.get(bytes(row)) for row in dst] == ids
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [root/'a.mkv', root/'b.mkv']
        parts = [encode(p, pic, q, Fraction(30000, 1001))
                 for p, pic, q in zip(paths, (src, dst), (0, level))]
        raw = list(map(decode, paths))
        for direction in (1, -1):
            files, blocks = paths[::direction], parts[::direction]
            report = json.loads(run([args.cli, *FLAGS, '--guard-replays', *files],
                                    allowed=(0, 2)).stdout)
            assert report['settings']['guard_replays']
            for key, (thumbs, pts) in zip(('left', 'right'), blocks):
                assert report[key+'_timing']['pts_us'] == [t*1000 for t in pts]
            check(args.ff, files, report, raw[::direction], root)
            for n in ('ref.yuv', 'test.yuv'):
                (root/n).unlink()
            maps = probe(args.probe, blocks[0][0], blocks[1][0])
            assert maps[0] == report['pairs']
            if direction == 1:
                forward = maps
            else:
                for actual, other in zip(forward, maps):
                    assert actual == [[j, i, d] for i, j, d in other]
        baseline = native(args.ff, *paths)
        return dict(scene=name, case=case, crf=level, left=list(range(len(src))), right=ids,
                    shared=[p[:2] for p in forward[0]], proposals=forward[1], native=baseline)


def summarize(rows):
    counts = Counter()
    for row in rows:
        truth, repeated = labels(row['left'], row['right'])
        counts.update(trials=1, eligible=len(truth))
        shared = set(map(tuple, row['shared']))
        stages = {k: {(i, j) for i, j, v in row['proposals'] if v >= level}
                  for k, level in [('motion', 1), ('color', 2), ('phase', 3)]}
        stages['adjacent'] = {(i, j) for i, j in stages['phase']
                              if (i-1, j-1) in stages['phase'] or (i+1, j+1) in stages['phase']}
        assert not stages['motion'] & shared
        for key, pairs in dict(native=set(map(tuple, row['native'])), shared=shared, **stages).items():
            counts[key+'_correct'] += len(pairs & truth)
            counts[key+'_repeat'] += len(pairs & repeated)
            counts[key+'_wrong'] += len(pairs-truth-repeated)
            if key in ('native', 'shared'):
                counts[key+'_missed'] += len(truth-pairs)
    return dict(sorted(counts.items()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe', 'output'):
        p.add_argument(key, type=lambda name: Path(name).resolve())
    args = p.parse_args()
    if not __debug__ or args.output.exists():
        p.error('Keep assertions enabled and choose a fresh results file')
    rows = [trial(args, *item) for item in inputs()]
    save(rows, args.output)


def save(rows, output):
    assert len(rows) == 93
    totals = {name: summarize(group) for name, group in
              [('prior_scenes', rows[:8]), ('new_scenes', rows[8:48]), ('bounce', rows[48:68]),
               ('targeted', rows[68:]), ('all', rows)]}
    print(totals)
    with output.open('x') as f:
        json.dump(dict(totals=totals, rows=rows), f, separators=(',', ':'))
        f.write('\n')


if __name__ == '__main__':
    main()
