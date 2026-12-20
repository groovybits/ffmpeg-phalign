"""Measure phase evidence at known frame positions, without running a matcher."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import test_detail as fixture
from test_paired_zoom import encode


def thumbnails(path):
    raw = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', path,
        '-filter_threads', '1', '-vf', 'scale=32:32:flags=area,format=gray',
        '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], timeout=60)
    return np.frombuffer(raw, 'u1').reshape(fixture.COUNT, 32, 32).astype('f8')


def center(x):
    return x - x.mean(axis=(1, 2), keepdims=True)


def dot(x, y):
    return (x*y).mean(axis=(1, 2), keepdims=True)


def remove(x, y):
    return x - (dot(x, y)/(dot(y, y)+1e-12))*y


def flags(a, b, side):
    if side == 16:
        a, b = [x.reshape(-1, 16, 2, 16, 2).mean(axis=(2, 4)) for x in (a, b)]
    mean = (a+b)*0.5
    error = center(b-a)
    motion = center(np.gradient(mean, axis=0))
    x, y = [center(g) for g in np.gradient(mean, axis=(1, 2))]
    # Remove contrast, then horizontal and vertical translation.
    light = center(mean)
    x = remove(x, light)
    y = remove(remove(y, light), x)
    for basis in (light, x, y):
        error = remove(error, basis)
        motion = remove(motion, basis)
    cross = dot(error, motion)
    energy = dot(motion, motion)
    shift = (cross/(energy+1e-12)).ravel()
    corr = (cross/(np.sqrt(dot(error, error)*energy)+1e-12)).ravel()
    rms = np.sqrt(energy).ravel()
    marked = np.zeros(len(a), dtype=bool)
    # Each derivative needs one more neighbor. Skip the unsupported edges.
    for i in range(4, len(a)-4):
        region = slice(i-3, i+4)
        votes = shift[region]*np.sign(shift[i])
        if rms[i] < 2.5 or abs(corr[i]) < 0.025 or not 0.025 <= abs(shift[i]) <= 0.55:
            continue
        marked[i] = (np.median(votes) >= 0.065 and np.count_nonzero(votes > 0) >= 6
                     and np.count_nonzero(votes > 0.09) >= 2 and np.max(np.abs(votes)) < 0.55
                     and np.min(rms[region]) >= 2.0)
    return marked


def run(root):
    for scene in ('zoom', 'weave', 'shapes', 'spiral'):
        src = (fixture.challenge(scene) if scene in ('zoom', 'spiral')
               else fixture.render(scene))
        _, _, mixed, labels = next(c for c in fixture.cases(src, True)
                                   if c[0] == 'blend_23_15')
        zone = np.array([i is None for i in labels])
        assert np.array_equal(np.flatnonzero(zone), np.arange(29, 52))
        ref = root/f'{scene}.mkv'
        encode(ref, src)
        a = thumbnails(ref)
        for crf in (27, 34, 39, 41):
            for arm, frames in [('clean', src), ('mix', mixed)]:
                path = root/f'{scene}-{crf}-{arm}.mkv'
                encode(path, frames, crf)
                b = thumbnails(path)
                for side in (16, 32):
                    marked = flags(a, b, side)
                    assert np.array_equal(marked, flags(b, a, side))
                    # Only indices 4 through 75 can be tested, inclusive.
                    assert not marked[:4].any() and not marked[-4:].any()
                    yield scene, crf, arm, side, marked[zone].sum(), marked[~zone].sum()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    args = parser.parse_args()
    if args.csv.exists():
        parser.error('Provide a new output path')
    with TemporaryDirectory() as directory:
        rows = list(run(Path(directory)))
    with args.csv.open('x') as out:
        print('scene,crf,arm,side,marked_inside,marked_outside', file=out)
        for row in rows:
            print(*row, sep=',', file=out)
    for side in (16, 32):
        hits = sum(r[4] for r in rows if r[3] == side and r[2] == 'mix')
        wrong = sum(r[5] + (r[4] if r[2] == 'clean' else 0) for r in rows if r[3] == side)
        print(side, 'blend flags', hits, 'clean flags', wrong)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
