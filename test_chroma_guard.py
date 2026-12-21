"""Check the shared chroma veto on compressed clips with known source timestamps."""
import argparse
from collections import Counter
from fractions import Fraction
from itertools import chain
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_chroma_motion import challenges, fresh, one_plane
from test_compound import native
from test_cut_boundary import encode
from test_region_fusion import extra
from test_regions import HERE, inputs
from test_replays import FLAGS, check, decode, labels, run


def pennant(planes, speed):
    """Luma changes every two ticks. A moving color pennant changes every tick."""
    y, x = np.indices((144, 256))
    v, u = np.indices((72, 128))
    field = np.random.default_rng(9473).integers(0, 147, (18, 32))
    frames = []
    for tick in range(128):
        k = tick//2
        lum = 47 + field[(y+3*k)//8 % 18, (x-2*k)//8 % 32]
        lum[y < 64] = 126
        flag = (abs(v-15) < 14) & ((u-speed*tick) % 128 < 21-abs(v-15))
        cb = np.where(flag, 208, 65) if planes != 'cr' else np.full_like(u, 128)
        cr = np.where(flag, 52, 193) if planes != 'cb' else np.full_like(u, 128)
        frames.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    src = np.asarray(frames, dtype='u1')
    assert len(set(map(bytes, src))) == len(src)
    assert np.array_equal(src[::2, :256*144], src[1::2, :256*144])
    return src


def vertical(planes):
    """A vertical crawl in a quiet panel with a one-sample registration error."""
    y, x = np.indices((144, 256))
    v, u = np.indices((72, 128))
    field = np.random.default_rng(7493).integers(0, 147, (18, 32))
    frames = []
    for k in range(64):
        lum = 47 + field[(y+3*k)//8 % 18, (x-2*k)//8 % 32]
        lum[x < 128] = 126
        flag = (abs(u-25) < 14) & ((v-2*k) % 72 < 21-abs(u-25))
        cb = np.where(flag, 208, 65) if planes != 'cr' else np.full_like(u, 128)
        cr = np.where(flag, 52, 193) if planes != 'cb' else np.full_like(u, 128)
        frames.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    src = np.asarray(frames, dtype='u1')
    shifted = src.copy()
    uv = shifted[:, 256*144:].reshape(64, 2, 72, 128)
    uv[:] = np.roll(uv, 1, axis=-2)
    return src, shifted


def controls():
    even, odd = list(range(0, 128, 2)), list(range(1, 128, 2))
    for planes in ('cb', 'cr', 'both'):
        name = 'pennant_' + planes
        vertical_src, vertical_shifted = vertical(planes)
        fast = pennant(planes, 3)
        slow = pennant(planes, 1)
        # Same timestamps. Move only the chroma samples by 1/2 or 1 sample.
        # For this periodic pattern the full shift exactly mimics a later tick.
        full = slow[::2].copy()
        uv = full[:, 256*144:].reshape(64, 2, 72, 128)
        uv[:] = np.roll(uv, 1, axis=-1)
        assert np.array_equal(full, slow[1::2])
        half = ((slow[::2].astype('u2') + full + 1)//2).astype('u1')
        for q in (28, 39):
            yield name, 'odd', q, fast[::2], fast[1::2], even, odd
            yield name, 'clean', q, fast[::2], fast[::2], even, even
            yield name, 'half_sample', q, slow[::2], half, even, even
            yield name, 'one_sample', q, slow[::2], full, even, even
            ids = list(range(64))
            yield name, 'vertical', q, vertical_src, vertical_shifted, ids, ids


def compare(args, root, paths, pts, raw):
    reports = []
    for enabled in (False, True):
        option = ['--guard-chroma'] if enabled else []
        report = json.loads(run([args.cli, *FLAGS, '--guard-replays', *option, *paths],
                                allowed=(0, 2)).stdout)
        assert report['settings']['guard_replays']
        assert report['settings'].get('guard_chroma', False) == enabled
        for side, timestamps in zip(('left', 'right'), pts):
            assert report[side+'_timing']['pts_us'] == [t*1000 for t in timestamps]
        out = root / ('on' if enabled else 'off')
        out.mkdir()
        check(args.ff, paths, report, raw, out, guard_chroma=enabled)
        assert len(report['matched_steps']) == len(report['sadd']['pairs']) == len(report['pairs'])
        reports.append(report)
    base, guarded = reports
    before = set(map(tuple, base['pairs']))
    after = set(map(tuple, guarded['pairs']))
    assert after <= before
    removed = before - after
    for k, side in enumerate(('left', 'right')):
        gaps = {tuple(g) for g in guarded[side+'_gaps']}
        assert gaps == {tuple(g) for g in base[side+'_gaps']} | {
            (p[k], 'chroma_conflict') for p in removed}
    lost = {i for i, _, _ in removed}
    for name in ('resolved_left', 'temporal_left', 'texture_recovered_left',
                 'context_recovered_left', 'sadd_left'):
        assert guarded[name] == [i for i in base[name] if i not in lost]
    assert guarded['overlay']['recovered_left'] == [
        i for i in base['overlay']['recovered_left'] if i not in lost]
    assert guarded['sadd']['pairs'] == [
        d for p, d in zip(base['pairs'], base['sadd']['pairs']) if p[0] not in lost]
    return base['pairs'], guarded['pairs']


def trial(args, scene, case, crf, src, target, left, right):
    assert len(src) == len(left) and len(target) == len(right)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root/'a.mkv', root/'b.mkv']
        pts = [encode(p, pic, q, Fraction(30000, 1001))[1]
               for p, pic, q in zip(paths, (src, target), (22, crf))]
        raw = list(map(decode, paths))
        for direction in (1, -1):
            out = root / str(direction)
            out.mkdir()
            pair_maps = compare(args, out, paths[::direction], pts[::direction], raw[::direction])
            if direction == 1:
                forward = pair_maps
            else:
                for actual, swapped in zip(forward, pair_maps):
                    assert actual == [[j, i, d] for i, j, d in swapped]
        return dict(scene=scene, case=case, crf=crf, left=left, right=right,
                    shared=[p[:2] for p in forward[0]], guarded=[p[:2] for p in forward[1]],
                    native=native(args.ff, *paths))


def summarize(rows):
    totals = Counter()
    for row in rows:
        good, repeats = labels(row['left'], row['right'])
        totals.update(trials=1, eligible=len(good))
        for name in ('shared', 'guarded', 'native'):
            pairs = set(map(tuple, row[name]))
            totals[name+'_correct'] += len(pairs & good)
            totals[name+'_repeat'] += len(pairs & repeats)
            totals[name+'_wrong'] += len(pairs-good-repeats)
            totals[name+'_missed'] += len(good-pairs)
    return dict(sorted(totals.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'output'):
        parser.add_argument(key, type=lambda v: Path(v).resolve())
    parser.add_argument('--fresh-only', action='store_true', help='Run just the new controls')
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output file')
    rows, totals = [], {}
    if not args.fresh_only:
        previous = json.loads((HERE/'chroma-motion.json').read_text())['rows']
        old_inputs = chain(inputs(), extra(), fresh(), one_plane(), challenges())
        for item, old in zip(old_inputs, previous, strict=True):
            r = trial(args, *item)
            assert all(r[k] == old[k] for k in old if k != 'votes'), item[:3]
            rows.append(r)
        assert len(rows) == 168
        totals['previous'] = summarize(rows)
        print('previous', totals['previous'], flush=True)
    for item in controls():
        r = trial(args, *item)
        rows.append(r)
        result = summarize([r])
        print(*item[:3], 'correct', result['shared_correct'], result['guarded_correct'],
              'wrong', result['shared_wrong'], result['guarded_wrong'], flush=True)
    assert len(rows) == (30 if args.fresh_only else 198)
    totals['fresh'] = summarize(rows[-30:])
    totals['all'] = summarize(rows)
    with args.output.open('x') as f:
        json.dump(dict(totals=totals, rows=rows), f, separators=(',', ':'))
        f.write('\n')
    print(totals)
    assert totals['all']['shared_correct'] == totals['all']['guarded_correct']
    assert totals['all']['shared_repeat'] == totals['all']['guarded_repeat']
    assert totals['all']['shared_wrong'] > totals['all']['guarded_wrong']


if __name__ == '__main__':
    main()
