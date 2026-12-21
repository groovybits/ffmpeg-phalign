"""Can a complete run be verified between two matches? Offline proposals only."""
import argparse
from fractions import Fraction
from itertools import chain, pairwise
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_chroma_guard import controls
from test_chroma_motion import challenges, fresh, one_plane
from test_compound import native
from test_cut_boundary import encode
from test_region_fusion import extra
from test_regions import HERE, inputs
from test_replays import FLAGS, check, decode, run


def gaps(pairs):
    for (i, j), (u, v) in pairwise(pairs):
        if 2 <= u-i == v-j <= 17:
            yield i, j, u-i


def energy(x):
    return int(x.ravel() @ x.ravel())


def distinct(x, other, j, cost):
    # Require the candidate to beat every other position in the local window.
    lo = max(0, j-18)
    diff = other[lo:j+19].astype(np.int64) - x
    flat = diff.reshape(len(diff), -1)
    rivals = np.einsum('ij,ij->i', flat, flat)
    rivals[j-lo] = 2**55
    return 20*int(rivals.min()) > 21*cost


def transition(dx, dy, residual):
    # Swapping the correspondence of the two times increases the sum
    # of squared errors by 2*dx.dy. Normalize by motion on both streams.
    cross = int(dx.ravel() @ dy.ravel())
    total = energy(dx) + energy(dy)
    order = total > 0 and 4*cross >= total
    # Compare the putative phase shift against a 5% mixture with this
    # neighbor. The average step is (dx+dy)/2, so the midpoint is 1/40.
    step = dx + dy
    phase = 80*abs(int(step.ravel() @ residual.ravel())) <= energy(step)
    return order, phase


def probe(a, b, pairs, left, right):
    """Return the same stages after exchanging inputs. Never read edit labels."""
    votes = []
    for i, j, width in gaps(pairs):
        x = a[i:i+width+1].astype(np.int64)
        y = b[j:j+width+1].astype(np.int64)
        edge = max(energy(x[k]-y[k]) for k in (0, width))
        run_votes = []
        for k in range(1, width):
            u, v = i+k, j+k
            if (left[u], right[v]) != ('ambiguous', 'ambiguous'):
                continue
            residual = y[k] - x[k]
            cost = energy(residual)
            rank = 1
            if distinct(x[k], b, v, cost) and distinct(y[k], a, u, cost):
                rank = 2
                tests = [transition(x[h]-x[k], y[h]-y[k], residual) for h in (k-1, k+1)]
                if all(ok for ok, _ in tests):
                    rank = 3
                    if 16*cost <= max(16*3072, 25*edge) and all(ok for _, ok in tests):
                        rank = 4
            run_votes.append([u, v, rank])
        # No neighbouring proposal may become a new anchor. Either the
        # entire original interval passed or none qualify for stage five.
        if len(run_votes) == width-1 and all(z == 4 for _, _, z in run_votes):
            for vote in run_votes:
                vote[2] = 5
        votes.extend(run_votes)
    return votes


def shuttle():
    """A moving shuttle with two brief low-contrast passages, over a fixed chart."""
    y, x = np.indices((144, 256))
    grid = np.random.default_rng(4491).integers(0, 92, (18, 32))[y//8, x//8]
    src = []
    for t in range(128):
        dx, dy = x-(31+3*t//2), y-int(72+29*np.sin(.055*t))
        small = 36 <= t < 56 or 82 <= t < 100
        size = 4 if small else 17
        shape = abs(dx)+abs(dy) <= size
        stripe = ((dx-2*dy)//4) % 2
        lum = np.where(shape, 124+29*stripe if small else 46+169*stripe, 62+grid)
        cb = np.where(shape, 75+20*stripe, 143-grid//4)[::2, ::2]
        cr = np.where(shape, 171+24*stripe, 90+grid//3)[::2, ::2]
        src.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    return np.asarray(src, dtype='u1')


def new_cases():
    from test_chroma_motion import orbit
    for name, src in [('shuttle', shuttle()), ('orbit_insert', orbit(8153))]:
        lookup = {bytes(p): i for i, p in enumerate(src)}
        assert len(lookup) == 128
        even = list(range(0, 128, 2))
        for case in ('intact', 'opposite', 'hold_skip', 'copy', 'blend5', 'blend25', 'pulse5'):
            ids = even.copy()
            if case == 'opposite':
                ids[19:27] = list(range(39, 55, 2))
            elif case == 'hold_skip':
                ids[19:27] = ids[20:27]+[ids[26]]
            elif case == 'copy':
                ids[19:27] = ids[6:14]
            target = src[ids]
            if case.startswith(('pulse', 'blend')):
                weight = 25 if case == 'blend25' else 5
                for k in ([22] if case == 'pulse5' else range(19, 27)):
                    target[k] = ((100-weight)*src[ids[k]].astype(int)
                                 + weight*src[ids[k]+1].astype(int)+50)//100
                    ids[k] = None
            assert [lookup.get(bytes(x)) for x in target] == ids
            for q in (28, 39):
                yield name, case, q, src[::2], target, even, ids


def trial(args, scene, case, crf, src, target, left, right):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root/'a.mkv', root/'b.mkv']
        data = [encode(p, arr, q, Fraction(30000, 1001))
                for p, arr, q in zip(paths, (src, target), (22, crf))]
        raw = list(map(decode, paths))
        planes = [np.frombuffer(b''.join(row), 'u1').reshape(-1, 3, 32, 32) for row, _ in data]
        for d in (1, -1):
            report = json.loads(run([args.cli, *FLAGS, '--guard-replays', '--guard-chroma',
                                     *paths[::d]], allowed=(0, 2)).stdout)
            for side, (_, pts) in zip(('left', 'right'), data[::d]):
                assert report[side+'_timing']['pts_us'] == [t*1000 for t in pts]
            sub = root / str(d)
            sub.mkdir()
            check(args.ff, paths[::d], report, raw[::d], sub, guard_chroma=True)
            current = [p[:2] for p in report['pairs']]
            flags = [dict(report[side+'_gaps']) for side in ('left', 'right')]
            votes = probe(*planes[::d], current, *flags)
            if d == 1:
                pairs, forward, distances = current, votes, report['pairs']
            else:
                assert forward == [[j, i, z] for i, j, z in votes]
                assert distances == [[j, i, z] for i, j, z in report['pairs']]
        return dict(scene=scene, case=case, crf=crf, left=left, right=right,
                    guarded=pairs, native=native(args.ff, *paths), votes=forward)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'output'):
        parser.add_argument(key, type=lambda v: Path(v).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output file')
    old = json.loads((HERE/'chroma-guard.json').read_text())['rows']
    items = chain(inputs(), extra(), fresh(), one_plane(), challenges(), controls())
    # An empty interval list cannot yield any proposals. Reuse the saved
    # output for those cases, and reproduce all remaining original maps.
    prior = []
    for item, row in zip(items, old, strict=True):
        assert item[:3] == (row['scene'], row['case'], row['crf'])
        if list(gaps(row['guarded'])):
            result = trial(args, *item)
            assert all(result[k] == v for k, v in row.items() if k != 'shared')
            prior.append(result['votes'])
        else:
            prior.append([])
    additions = [trial(args, *item) for item in new_cases()]
    assert len(prior) == 198 and len(additions) == 28
    with args.output.open('x') as f:
        json.dump(dict(prior=prior, fresh=additions), f, separators=(',', ':'))
        f.write('\n')


if __name__ == '__main__':
    main()
