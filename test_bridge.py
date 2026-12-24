# Copyright (c) 2026 Christi Kennedy
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare pair indices, distances, timing steps and known identities in both directions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np

W, H = 160, 96


def clip(n, seed):
    y, x = np.indices((H, W), dtype=np.int32)
    for t in range(n):
        u, v = x + 3*t + seed*31, y + t//2 + seed*11
        yy = 35 + ((u//17 + v//19) % 2)*91 + (u*3 + v*2 + (u*v)//117) % 73
        yy[(x-(t*5 % W))**2 + (y-(t*7 % H))**2 < 14**2] = 220
        cb, cr = 78 + (u//2+v) % 98, 88 + (v//2-u) % 85
        yield np.concatenate([yy.ravel(), cb[::2, ::2].ravel(), cr[::2, ::2].ravel()]).astype('uint8').tobytes()


def video(path, pictures, rate, lossy=False):
    codec = ['libx264', '-crf', '22', '-preset', 'veryfast'] if lossy else ['ffv1']
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'rawvideo', '-s',
                    f'{W}x{H}', '-pix_fmt', 'yuv420p', '-r', rate, '-i', '-', '-c:v', *codec,
                    '-threads', '2', '-fps_mode', 'passthrough', path],
                   input=b''.join(pictures), check=True, timeout=90)


def fixtures():
    ids = list(range(120))
    for count in (24, 144, 1200):
        yield f'insert_{count}', ids, ids[:40]+list(range(120, 120+count))+ids[40:], '60', '60', False
    yield 'insert_1200_h264', ids, ids[:40]+list(range(120, 1320))+ids[40:], '60', '60', True
    yield 'startup_600', ids, list(range(120, 720))+ids, '60', '60', False
    yield 'drop_60_30', ids, ids[::2], '60000/1001', '30000/1001', False
    yield 'drop_60_24', ids, [i*5//2 for i in range(48)], '60', '24', False
    yield 'repeat_24_30', ids[:96], [i*4//5 for i in ids], '24', '30', False
    yield 'cadence_change', ids, ids[:60]+ids[60::2], '60', '60', False
    yield 'even_odd', ids[::2], ids[1::2], '30', '30', False
    yield 'unrelated', ids, list(range(120, 240)), '60', '60', False


def compare(ff, cli, left, right, relock, enhanced=False, context=False):
    flags = ['--phash', 'mean64', '--temporal', '--sadd', '--check-mixes', '--recover-overlays']
    if relock:
        flags.append('--relock')
    if context:
        flags.append('--context')
    if enhanced:
        flags.extend(['--texture', '--blend-guard'])
    p = subprocess.run([cli, *flags, left, right], capture_output=True, timeout=60)
    if p.returncode not in (0, 2):
        raise RuntimeError(p.stderr[-500:])
    report = json.loads(p.stdout)
    extra = ':texture=1:blend_guard=1' if enhanced else ''
    if context:
        extra += ':context=1'
    graph = f'[0:v][1:v]framealign=relock={int(relock)}{extra}[a][b]'
    p = subprocess.run([ff, '-nostdin', '-xerror', '-nostats', '-hide_banner',
                        '-i', left, '-i', right, '-filter_complex', graph,
                        '-map', '[a]', '-map', '[b]', '-f', 'null', '-'],
                       capture_output=True, timeout=60)
    if p.returncode:
        raise RuntimeError(p.stderr[-500:])
    summary = re.findall(rb'framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)', p.stderr)
    assert len(summary) == 1
    assert list(map(int, summary[0])) == [report['left_count'], report['right_count'], report['matched_count']]
    found = re.findall(rb'pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+) .*?steps=(\d+),(\d+),(\d+)', p.stderr)
    items = [list(map(int, row)) for row in found]
    assert [r[:3] for r in items] == report['pairs'], 'Rust and filter pair lists differ'
    if relock:
        assert [r[3:] for r in items] == report['matched_steps'], 'timing steps differ'
    return {(i, j) for i, j, _ in report['pairs']}, Counter((r[3], r[4]) for r in items if r[5] >= 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ffmpeg', type=Path)
    parser.add_argument('framealign', type=Path)
    parser.add_argument('--enhanced', action='store_true', help='Enable texture recovery and blend guard in both paths')
    parser.add_argument('--context', action='store_true', help='Check motion before and after a candidate')
    args = parser.parse_args()
    ff, cli = args.ffmpeg.resolve(strict=True), args.framealign.resolve(strict=True)
    media = list(clip(120, 1)) + list(clip(1200, 13))
    assert len(set(media)) == len(media)
    with tempfile.TemporaryDirectory() as tmp:
        for name, a, b, arate, brate, lossy in fixtures():
            ac, bc = Counter(a), Counter(b)
            truth = {(i, b.index(x)) for i, x in enumerate(a) if ac[x] == bc[x] == 1}
            left = Path(tmp)/(name+'-a.mkv')
            right = Path(tmp)/(name+'-b.mkv')
            video(left, [media[i] for i in a], arate)
            video(right, [media[i] for i in b], brate, lossy)
            for relock in (False, True):
                pairs, steps = compare(ff, cli, left, right, relock, args.enhanced, args.context)
                rev, _ = compare(ff, cli, right, left, relock, args.enhanced, args.context)
                wrong = sum(a[i] != b[j] for i, j in pairs)
                repeated = len(pairs - truth) - wrong
                asym = len(pairs ^ {(j, i) for i, j in rev})
                print(name, int(relock), len(truth), len(pairs & truth), wrong,
                      repeated, asym, dict(steps), flush=True)
                assert not (wrong or repeated or asym), name
                if relock and name in ('insert_144', 'insert_1200', 'startup_600'):
                    assert pairs == truth
                if relock and name == 'drop_60_30':
                    assert steps[2, 1] >= 50
                if relock and name == 'drop_60_24':
                    assert steps[5, 2] >= 35
                if relock and name == 'repeat_24_30':
                    assert steps[4, 5] >= 50


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
