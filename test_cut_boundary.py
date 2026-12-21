"""Generate edits and check both front ends and an isolated timing diagnostic."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from itertools import pairwise
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from test_exposure import cases
from test_phase_window import SCALE
from test_sequence import matches


def encode(path, src, crf, rate, *, intra=False):
    subprocess.run([
        'ffmpeg', '-nostdin', '-v', 'error', '-n', '-filter_threads', '1',
        '-f', 'rawvideo', '-s', '256x144', '-pix_fmt', 'yuv420p',
        '-r', str(rate), '-i', '-', '-c:v', 'libx264', '-crf', str(crf),
        '-preset', 'veryfast', '-threads', '1', *(['-g', '1'] if intra else []),
        '-fps_mode', 'passthrough', path,
    ], input=src.tobytes(), check=True, timeout=60)
    probe = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'frame=pts:stream=time_base', '-of', 'json', path,
    ], timeout=60))
    assert probe['streams'][0]['time_base'] == '1/1000'
    ticks = [r['pts'] for r in probe['frames']]
    assert ticks == [int(i*1000/rate + Fraction(1, 2)) for i in range(len(src))]
    raw = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-filter_threads', '1',
        '-i', path, '-vf', SCALE, '-threads', '1', '-pix_fmt', 'gray',
        '-fps_mode', 'passthrough', '-f', 'rawvideo', '-',
    ], timeout=60)
    assert len(raw) == len(src)*3072
    return [raw[i:i+3072] for i in range(0, len(raw), 3072)], ticks


def proposals(binary, a, b, pairs):
    """Examine only nonuniform gaps with an observed match at each end."""
    def predict(a, b, pairs):
        direct, windows, blocks = [], [], []
        for (x, y), (u, v) in pairwise(sorted(pairs)):
            m, n = u-x, v-y
            assert m > 0 and n > 0
            if m == n or max(m, n) > 32:
                continue
            side = int(m < n)
            origin = y if side else x
            gap = abs(m-n)
            if min(m, n) == 1:
                direct.append((side, origin+1, gap))
                continue
            blocks.append(bytes([m+1, n+1]) + b''.join(a[x:u+1]+b[y:v+1]))
            windows.append((side, origin, gap))
        rows = subprocess.check_output([binary], input=b''.join(blocks), timeout=20)
        prior, guarded, kept = [], [], []
        for (side, origin, gap), row in zip(windows, rows.splitlines(), strict=True):
            which, index, ok = map(int, row.split())
            assert which == side and ok in (0, 1, 2)
            if index > 0:
                point = (side, origin+index, gap)
                prior.append(point)
                if ok:
                    guarded.append(point)
                if ok == 2:
                    kept.append(point)
        return direct, prior, guarded, kept

    result = predict(a, b, pairs)
    reverse = predict(b, a, [(j, i) for i, j in pairs])
    assert result == tuple([(1-k, i, n) for k, i, n in row] for row in reverse)
    return result


def new_scene(seed):
    # Slow horizontal travel over a patterned field with independently moving
    # low-contrast shapes. One scene accelerates, the other reverses midway.
    rng = np.random.default_rng(seed)
    y, x = np.indices((144, 256))
    base = rng.integers(0, 44, (18, 54))
    frames = []
    for t in range(80):
        travel = t*t//100 if seed == 193 else min(t, 80-t)
        u = x + travel
        value = base[y//8, u//8]
        dist = (x-(23+t*2))**2 + (y-67)**2
        dark = (dist < 28**2).astype(int)
        lum = 100 + value - 35*dark + 12*((u+y)//6 % 2)
        lum[(x-t*2-37)**2 + (y-117)**2 < 11**2] = 193
        cb = (98 + value//2 + 26*dark)[::2, ::2]
        cr = (148 - value//3 - 17*dark)[::2, ::2]
        frames.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    return np.array(frames, dtype='u1')


def examples():
    for group, items in [('fixed', list(cases('fresh'))+list(cases('confirm'))),
                         ('new', [('accelerate', new_scene(193)), ('turn', new_scene(491))])]:
        for name, src in items:
            assert len(set(map(bytes, src))) == len(src) == 80
            for crf in (25, 36):
                yield group, name, src, crf


def edited(src, case):
    ids = list(range(80))
    altered = set()
    if case in ('single', 'triple', 'blend', 'overlay', 'double'):
        if case == 'double':
            del ids[43]
            del ids[39]
        else:
            del ids[41:44 if case == 'triple' else 42]
    if case in ('near', 'far'):
        del ids[42 if case == 'near' else 61]
        del ids[40]
    if case == 'compound':
        # A three-picture hole followed by two repeats. The net length
        # difference is one, which is the wrong size to report as a skip.
        del ids[40:43]
        ids[42:42] = [ids[41]]*2
    if case == 'reverse_cut':
        del ids[34]
        ids[35:40] = ids[35:40][::-1]
    if case in ('early', 'late', 'longer'):
        start = {'early': 22, 'late': 57, 'longer': 34}[case]
        length = 5 if case == 'longer' else 3
        del ids[start:start+length]
        ids[start+2:start+2] = [ids[start+1]]*(length-1)
    if case == 'hold':
        ids[41:41] = [40]*3
    if case == 'exchange':
        ids[38:45] = ids[38:45][::-1]
    if case in ('half', 'fifths'):
        ids = [i*(2 if case == 'half' else 5)//(1 if case == 'half' else 2)
               for i in range(40 if case == 'half' else 32)]
    out = src[ids].copy()
    if case == 'blend':
        for j in (35, 36, 40, 41, 45, 46):
            f = src[ids[j]].astype('i')
            out[j] = (95*f + 5*src[ids[j]+1].astype('i') + 50)//100
            assert np.any(f != out[j])
            altered.add(j)
    if case == 'pulse':
        for j in (33, 34, 40, 42, 43, 44):
            f = src[ids[j]].astype('i')
            out[j] = (9*f + src[ids[j]+1].astype('i') + 5)//10
            assert np.any(f != out[j])
            altered.add(j)
    if case == 'overlay':
        out[:, :256*144].reshape(len(ids), 144, 256)[32:49, 18:32, 31:67] = 226
        altered.update(range(32, 49))
    return ids, altered, out


def extra_examples():
    for tag in ('patches', 'verify'):
        for name, src in cases(tag):
            for crf in (28, 38):
                yield 'stress', name, src, crf


def extra_controls():
    for tag in ('fresh', 'patches', 'verify', 'confirm'):
        for name, src in cases(tag):
            yield 'shifted', name, src, 29


def study(args, group, name, src, crf):
    rows = []
    with TemporaryDirectory() as folder:
        root = Path(folder)
        rate = Fraction(60000, 1001)
        a = root/'a.mkv'
        left, lp = encode(a, src, 23, rate)
        trials = ('single', 'triple', 'blend', 'overlay', 'double', 'hold',
                  'exchange', 'clean', 'half', 'fifths')
        if group == 'stress':
            trials = ('near', 'far', 'compound', 'reverse_cut', 'pulse', 'hold', 'single')
        if group == 'shifted':
            trials = ('early', 'late', 'longer')
        for case in trials:
            b = root/(case+'.mkv')
            ids, altered, dst = edited(src, case)
            target = {'half': rate/2, 'fifths': rate*2/5}.get(case, rate)
            right, rp = encode(b, dst, crf, target)
            pairs = matches(args.cli, args.ff, a, b, len(src), len(ids))
            counts = Counter(ids)
            gt = {(i, j) for j, i in enumerate(ids) if counts[i] == 1 and j not in altered}
            direct, raw, guarded, kept = proposals(args.probe, left, right, pairs)
            rows.append(dict(group=group, scene=name, crf=crf, case=case, rate=str(target),
                             left_pts=lp, right_pts=rp, ids=ids, altered=sorted(altered),
                             pairs=sorted(pairs), eligible=len(gt), correct=len(pairs & gt),
                             wrong=len(pairs-gt), direct=direct, raw=raw, guarded=guarded, kept=kept))
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('cli', 'ff', 'probe', 'result'):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    if not __debug__ or args.result.exists():
        parser.error('Enable assertions and use a fresh report path')
    for field in ('cli', 'ff', 'probe'):
        setattr(args, field, getattr(args, field).resolve(strict=True))
    inputs = [*examples(), *extra_examples(), *extra_controls()]
    with ThreadPoolExecutor(2) as pool, args.result.open('x') as out:
        for batch in pool.map(lambda item: study(args, *item), inputs):
            for row in batch:
                print(json.dumps(row, separators=(',', ':')), file=out)
            out.flush()
            print(batch[0]['scene'], batch[0]['crf'], flush=True)
