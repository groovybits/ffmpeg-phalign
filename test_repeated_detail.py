"""Generated controls for the offline Rust probe. No candidate is promoted."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_compound import native
from test_cut_boundary import encode
from test_replays import FLAGS, check, decode, run


def target(flat=False):
    """A small color target crosses a static textured brightness field."""
    y, x = np.indices((144, 256))
    lum = 51 + ((x // 10 + y // 8) % 2) * 84 + (3*x + y) % 23
    if not flat:
        lum += 55 * ((x // 67 + y // 44) % 2)
    y, x = np.indices((72, 128))
    pictures = []
    for t in range(112):
        dx, dy = x - t - 8, y - 35 - (t % 17) // 3
        disk = dx*dx + dy*dy < 48
        mark = np.abs(dx+dy) < 3
        cb = np.where(disk, np.where(mark, 52, 205), 128)
        cr = np.where(disk, np.where(mark, 210, 70), 128)
        pictures.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    return np.asarray(pictures, dtype='u1')


def second_target():
    """Unseen until after choosing the fine-scale test. A smaller split diamond."""
    y, x = np.indices((144, 256))
    lum = 43 + 82*((x//42 + y//35) % 2) + (x + y) % 31
    y, x = np.indices((72, 128))
    pictures = []
    for t in range(112):
        u = x - 116 + t
        v = y - 34 - round(14*np.cos(t/12))
        diamond = abs(u)+abs(v) <= 5
        cb = np.where(diamond, np.where(u < 0, 88, 175), 121)
        cr = np.where(diamond, np.where(v < 0, 191, 73), 139)
        pictures.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    return np.asarray(pictures, dtype='u1')


def fine(raw, index):
    # Keep native 128x72 chroma. Average brightness on the same grid.
    frame = np.frombuffer(raw[index], 'u1').astype(np.int32)
    y = frame[:256*144].reshape(72, 2, 128, 2)
    y = (y.sum(axis=(1, 3))+2)//4
    uv = frame[256*144:].reshape(2, 72, 128)
    return np.concatenate((y[None], uv)).reshape(3, 9, 8, 16, 8).transpose(
        0, 1, 3, 2, 4).reshape(-1, 64)


def consistent(a, b, i, j):
    # At half cadence a 5% mixture toward an intermediate picture
    # can shift motion by 2.5% of a step. Test half of that shift.
    x, y = fine(a, i), fine(b, j)
    for d in (-1, 1):
        u, v = fine(a, i+d)-x, fine(b, j+d)-y
        energy = (u*u+v*v).sum(axis=1)
        k = energy.argmax()
        cross = u[k] @ v[k]
        if not energy[k] or 4*cross < energy[k]:
            return False
        if 160*abs((u[k]+v[k]) @ (y[k]-x[k])) > energy[k]+2*cross:
            return False
    return True


def hard_cases():
    # An intervening instant very close to the previous exposure. The
    # target moves only a fifth of the way in the first half of each step.
    source = second_target()[::2]
    halfway = (4*source[:-1].astype(int) + source[1:].astype(int) + 2)//5
    edited = ((95*source[:-1].astype(int)+5*halfway+50)//100).astype('u1')
    assert set(map(bytes, edited)).isdisjoint(map(bytes, source))
    ids = list(range(56))
    for name, positions in [('control', []), ('pulse', [26]), ('run', range(18, 34))]:
        target = source.copy()
        right = ids.copy()
        for i in positions:
            target[i] = edited[i]
            right[i] = None
        yield 'slow_' + name, source, target, ids, right


def cases():
    for prefix, source in [('disk', target()), ('diamond', second_target())]:
        for name, a, b, left, right in variants(source, prefix == 'disk'):
            yield prefix + '_' + name, a, b, left, right
    yield from hard_cases()


def variants(src, flat_control):
    ids = list(range(0, 112, 2))
    assert len(set(map(bytes, src))) == 112
    if flat_control:
        flat = target(flat=True)[ids]
        yield 'flat', flat, flat, ids, ids
    for name, right in [('intact', ids), ('skip', ids[3:26]+ids[29:]),
                        ('hold', ids[:24]+[ids[23]]*4+ids[24:]),
                        ('odd', list(range(1, 112, 2)))]:
        yield name, src[ids], src[right], ids, right
    for w in (5, 25):
        mixed = ((100-w)*src[::2].astype(int) + w*src[1::2].astype(int)+50)//100
        assert set(map(bytes, mixed.astype('u1'))).isdisjoint(map(bytes, src))
        yield f'blend{w}', src[ids], mixed.astype('u1'), ids, [None]*len(ids)
        if w == 5:
            pulse = src[ids]
            pulse[26] = mixed[26]
            yield 'pulse5', src[ids], pulse, ids, ids[:26]+[None]+ids[27:]


def frontends(cli, ff, root, paths, ticks, probe=None):
    raw = list(map(decode, paths))
    for d in (1, -1):
        files = paths[::d]
        report = json.loads(run([cli, *FLAGS, '--guard-replays', '--guard-chroma',
                                 *files], allowed=(0, 2)).stdout)
        for side, pts in zip(('left', 'right'), ticks[::d]):
            assert report[side+'_timing']['pts_us'] == [t*1000 for t in pts]
        sub = root / str(d)
        sub.mkdir()
        check(ff, files, report, raw[::d], sub, guard_chroma=True)
        found = [tuple(p[:2]) for p in report['pairs']]
        votes = []
        if probe:
            left, right = [dict(report[side+'_gaps']) for side in ('left', 'right')]
            command = [probe] + [p.with_suffix('.bin') for p in files]
            for line in run(command).stdout.splitlines():
                i, j, level = map(int, line.split())
                if left.get(i) == right.get(j) == 'ambiguous' and all(
                        (u-i)*(v-j) > 0 for u, v in found):
                    if level == 3 and consistent(*raw[::d], i, j):
                        level = 4
                    votes.append([i, j, level])
        fine_pairs = {(i, j) for i, j, stage in votes if stage == 4}
        for row in votes:
            i, j, stage = row
            if stage == 4 and (i-1, j-1) in fine_pairs and (i+1, j+1) in fine_pairs:
                row[2] = 5
        if d == 1:
            pairs, mixes, forward = report['pairs'], report['possible_mixtures'], votes
        else:
            assert pairs == [[j, i, z] for i, j, z in report['pairs']]
            assert forward == sorted([j, i, z] for i, j, z in votes)
    return dict(shared=[p[:2] for p in pairs], native=native(ff, *paths),
                possible_mixtures=[p[:2] for p in mixes], proposals=forward)


def trial(cli, ff, probe, level, name, src, target, a, b):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root/'a.mkv', root/'b.mkv']
        ticks = []
        for p, frames, crf in zip(paths, (src, target), (0 if level == 0 else 22, level)):
            planes, pts = encode(p, frames, crf, Fraction(30000, 1001))
            p.with_suffix('.bin').write_bytes(b''.join(planes))
            ticks.append(pts)
        return dict(case=name, crf=level, left=a, right=b,
                    **frontends(cli, ff, root, paths, ticks, probe))


def recount(rows):
    for row, (level, case) in zip(rows, ((v, c) for v in (0, 24, 38) for c in cases()), strict=True):
        name, _, _, a, b = case
        assert (row['crf'], row['case'], row['left'], row['right']) == (level, name, a, b)
        counts = Counter(b)
        def label(i, j):
            assert 0 <= i < len(a) and 0 <= j < len(b)
            if a[i] != b[j]:
                return 'wrong'
            return 'correct' if counts[b[j]] == 1 else 'copy'
        votes = row['proposals']
        assert all(1 <= z <= 5 for i, j, z in votes)
        assert len(set(i for i, j, z in votes)) == len(set(j for i, j, z in votes)) == len(votes)
        assert all((i-u)*(j-v) > 0 for i, j, _ in votes for u, v in row['shared'])
        fine_pairs = {(i, j) for i, j, stage in votes if stage >= 4}
        for i, j in fine_pairs:
            expected = (i-1, j-1) in fine_pairs and (i+1, j+1) in fine_pairs
            assert ([i, j, 5] in votes) == expected
        scores = []
        for stage in (1, 2, 3, 4, 5):
            c = Counter(label(i, j) for i, j, z in votes if z >= stage)
            scores.append([c['correct'], c['wrong'], c['copy']])
        print(level, name, scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe', 'output'):
        parser.add_argument(key, type=lambda v: Path(v).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output filename')
    rows = [trial(args.cli, args.ff, args.probe, level, *case)
            for level in (0, 24, 38) for case in cases()]
    recount(rows)
    with args.output.open('x') as out:
        json.dump(rows, out, separators=(',', ':'))
        out.write('\n')


if __name__ == '__main__':
    main()
