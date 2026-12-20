"""Generate original scenes. Compare the same files with and without extra evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import re
from tempfile import TemporaryDirectory

import numpy as np

W, H, COUNT = 256, 144, 80
PROFILE = ['--phash', 'mean64', '--temporal', '--sadd', '--check-mixes', '--recover-overlays', '--relock']
OPTIONS = {'baseline': [], 'texture': ['--texture'], 'combined': ['--texture', '--blend-guard']}


def render(scene):
    y, x = np.indices((H, W), dtype=np.int32)
    frames = []
    for t in range(COUNT):
        if scene == 'weave':
            u = x + np.where(x < 117, t*6, -t*4)
            v = y + np.where(y < 81, 3*t, -5*t)
            lines = ((u+v)//21 + (u-v)//19) % 2
            luma = 35 + 122*lines + (u*3 + v + (u*v)//73) % 55
        else:
            u, v = x + t, y - t//3
            luma = 52 + (u//52 + v//40) % 2 * 31 + (u*2+v*3) % 69
            for k in range(4):
                cx = (27 + 71*k + (k+2)*t) % W
                cy = 21 + (t*(4-k)+23*k) % (H-42)
                shape = (x-cx)**2 + (y-cy)**2 < (10+k*4)**2
                luma[shape] = [222, 25, 183, 42][k]
        cb = 75 + (u//3 + v//4) % 100
        cr = 82 + (u//4 - v//3) % 89
        frames.append(np.concatenate([luma.ravel(), cb[::2, ::2].ravel(),
                                      cr[::2, ::2].ravel()]).astype('uint8'))
    return np.array(frames)


def challenge(scene):
    if scene == 'zoom':
        frames = subprocess.check_output([
            'ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
            f'mandelbrot=size={W}x{H}:rate=30:maxiter=150:end_pts=100:end_scale=0.06',
            '-frames:v', str(COUNT), '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], timeout=60)
        return np.frombuffer(frames, np.uint8).reshape(COUNT, -1)
    y, x = np.indices((H, W), dtype=np.float64)
    y -= H/2
    x -= W/2
    frames = []
    for i in range(COUNT):
        radius = np.hypot(x+20*np.cos(i*0.063), y+12*np.sin(i*0.085))
        angle = np.arctan2(y, x) + 0.075*i
        pattern = (np.sin(12*angle + radius*0.15) > 0).astype('int32')
        luma = 25 + pattern*140 + (radius + 0.5*x + i) % 54
        cb, cr = 115+32*np.cos(angle*3), 128+55*np.sin(radius/8+0.1*i)
        frames.append(np.concatenate([luma.ravel(), cb[::2, ::2].ravel(),
                                      cr[::2, ::2].ravel()]).astype('uint8'))
    return np.array(frames)


def cases(src, stress):
    ids = np.arange(len(src))
    yield 'unchanged', src, src, list(ids)
    keep = np.delete(ids, [0, 1, 2, 36, 37, 38, 62])
    yield 'edits', src, src[keep], list(keep)
    held = np.insert(ids, 25, [24]*5)
    yield 'freeze', src, src[held], list(held)
    badge = src.copy()
    strip = badge[:, :W*H].reshape(COUNT, H, W)[:, 89:123, 17:87]
    strip[:] = 224
    strip[:, 4:-4, 4:-4] = 43
    yield 'badge', src, badge, list(ids)
    for length, weight, offset in [(1, 25, 1), (5, 25, -1), (23, 15, 1), (23, 32, -1)]:
        a = 29
        b = a + length
        dst = src.copy()
        dst[a:b] = (src[a:b].astype('int32')*(100-weight)
                    + src[a+offset:b+offset].astype('int32')*weight + 50)//100
        yield f'blend_{length}_{weight}', src, dst, list(ids[:a])+[None]*length+list(ids[b:])
    if stress:
        # A fixed overlay can mask a blend. Check the content outside it.
        for weight in (15, 35):
            mixed = badge.copy()
            mixed[23:44] = (badge[23:44].astype('int32')*(100-weight)
                            + badge[24:45].astype('int32')*weight + 50)//100
            yield f'badge_mix_{weight}', src, mixed, list(ids[:23])+[None]*21+list(ids[44:])
    yield 'all_mixed', src, ((src[1:].astype('int32')+src[:-1]+1)//2).astype('uint8'), [None]*(len(src)-1)
    yield 'even_odd', src[::2], src[1::2], [None]*(len(src)//2)


def encode(path, frames, rate, crf=None):
    codec = ['ffv1'] if crf is None else ['libx264', '-crf', str(crf), '-preset', 'veryfast']
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'rawvideo', '-s',
                    f'{W}x{H}', '-pix_fmt', 'yuv420p', '-r', rate, '-i', '-', '-c:v',
                    *codec, '-threads', '2', '-fps_mode', 'passthrough', path],
                   input=frames.tobytes(), check=True, timeout=60)


def match(binary, extra, a, b):
    p = subprocess.run([binary, *PROFILE, *extra, a, b], capture_output=True, timeout=50)
    if p.returncode not in (0, 2):
        raise RuntimeError(p.stderr.decode(errors='replace')[-240:])
    return json.loads(p.stdout)


def check_filter(ff, mode, a, b, report):
    filt = 'framealign=relock=1'
    if '--context' in OPTIONS[mode]:
        filt += ':context=1'
    if '--texture' in OPTIONS[mode]:
        filt += ':texture=1'
    if '--blend-guard' in OPTIONS[mode]:
        filt += ':blend_guard=1'
    p = subprocess.run([ff, '-v', 'info', '-nostats', '-hide_banner', '-xerror', '-nostdin',
                        '-i', a, '-i', b, '-filter_complex', f'[0:v][1:v]{filt}[r][c]',
                        '-map', '[r]', '-map', '[c]', '-f', 'null', '-'],
                       capture_output=True, timeout=50, check=True)
    log = p.stderr
    counts = re.findall(rb'framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)', log)
    assert len(counts) == 1 and list(map(int, counts[0])) == [
        report[k] for k in ('left_count', 'right_count', 'matched_count')]
    pairs = re.findall(rb'pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+)', log)
    steps = re.findall(rb'steps=(\d+),(\d+),(\d+)', log)
    assert [list(map(int, x)) for x in pairs] == report['pairs']
    assert [list(map(int, x)) for x in steps] == report['matched_steps']


def run(binary, folder, modes, stress, ff):
    names = ['zoom', 'spiral'] if stress else ['weave', 'shapes']
    for scene in names:
        src = challenge(scene) if stress else render(scene)
        for name, left, right, ids in cases(src, stress):
            idx = {bytes(f): i for i, f in enumerate(left)}
            assert len(idx) == len(left) and len(ids) == len(right)
            if name.startswith('badge'):
                # The same underlying source picture is eligible outside the logo.
                mask = np.ones(left.shape[1], dtype=bool)
                mask[:W*H].reshape(H, W)[89:123, 17:87] = False
                outside = {bytes(f): i for i, f in enumerate(left[:, mask])}
                assert len(outside) == len(left)
                assert [outside.get(bytes(f)) for f in right[:, mask]] == ids
            else:
                assert [idx.get(bytes(f)) for f in right] == ids
            freq = Counter(ids)
            truth = {(int(i), j) for j, i in enumerate(ids) if i is not None and freq[i] == 1}
            rate = '15' if name == 'even_odd' else '30'
            a = folder/f'{scene}-{name}-ref.mkv'
            encode(a, left, rate)
            for crf in (27, 39):
                b = folder/f'{scene}-{name}-{crf}.mkv'
                encode(b, right, rate, crf)
                row = dict(scene=scene, case=name, crf=crf, eligible=len(truth))
                for mode in modes:
                    j = match(binary, OPTIONS[mode], a, b)
                    back = match(binary, OPTIONS[mode], b, a)
                    assert (len(left), len(right)) == (j['left_count'], j['right_count'])
                    assert (len(right), len(left)) == (back['left_count'], back['right_count'])
                    assert j['pairs'] == [[y, x, d] for x, y, d in back['pairs']], (scene, name, crf, mode)
                    if ff is not None and mode == 'combined':
                        check_filter(ff, mode, a, b, j)
                        check_filter(ff, mode, b, a, back)
                    pairs = {(i, k) for i, k, _ in j['pairs']}
                    assert len(pairs) == len(j['pairs'])
                    errors = pairs - truth
                    reasons = Counter('disjoint' if name == 'even_odd' else
                                      'blend' if ids[k] is None else 'repeat' if ids[k] == i
                                      else 'wrong_index' for i, k in errors)
                    row[mode] = dict(correct=len(pairs & truth), missed=len(truth-pairs),
                                     wrong=len(errors), types=dict(reasons))
                yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--modes', nargs='+', choices=OPTIONS, default=list(OPTIONS))
    parser.add_argument('--challenge', action='store_true', help='Fractal zoom, rotating pattern and overlays with blends')
    parser.add_argument('--filter', type=Path, help='Also check the combined mode against the in-process FFmpeg filter')
    args = parser.parse_args()
    ff = args.filter.resolve(strict=True) if args.filter else None
    if ff and 'combined' not in args.modes:
        parser.error('--filter requires the combined mode')
    binary = args.binary.resolve(strict=True)
    if args.output.exists():
        raise SystemExit('Use a fresh output path')
    with TemporaryDirectory() as tmp:
        rows = []
        for row in run(binary, Path(tmp), args.modes, args.challenge, ff):
            rows.append(row)
            print(row['scene'], row['case'], row['crf'], row['eligible'],
                  [(k, row[k]['correct'], row[k]['wrong']) for k in args.modes], flush=True)
    print('eligible', sum(r['eligible'] for r in rows))
    for mode in args.modes:
        print(mode, {k: sum(row[mode][k] for row in rows) for k in ('correct', 'missed', 'wrong')})
    report = dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  ffmpeg=subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0],
                  filter_verified=ff is not None, rows=rows)
    with args.output.open('x') as f:
        json.dump(report, f, indent=2)
        f.write('\n')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
