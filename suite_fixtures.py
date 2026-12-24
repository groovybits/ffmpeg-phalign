# Copyright (c) 2026 Christi Kennedy
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated-media helpers from groovybits/ffmpeg-phalign, commit 719721a3.

FLAGS and run come from test_scene_overview.py, moving from test_replays.py,
pendulum and fresh from test_gap_trace.py, SCALE from test_phase_window.py
and encode from test_cut_boundary.py. See LICENSE and NOTICE.
"""
from fractions import Fraction
import json
import subprocess

import numpy as np

from scene_inputs import W, H

FLAGS = ['--phash', 'mean64', '--temporal', '--sadd', '--check-mixes',
         '--recover-overlays', '--relock', '--texture', '--blend-guard', '--context']
SCALE = ('split=2[a][b];[a]scale=32:32:flags=area,format=gray[y];'
         '[b]scale=32:32:flags=area,format=yuv444p,extractplanes=u+v[u][v];'
         '[y][u][v]vstack=inputs=3')


def run(args, data=None, allowed=(0,)):
    p = subprocess.run(args, input=data, capture_output=True, timeout=60)
    if p.returncode not in allowed:
        raise RuntimeError(p.stderr.decode(errors='replace')[-400:])
    return p


def moving(seed, count=80):
    """New textured moving panels. The source lineage is fixed before encoding."""
    rng = np.random.default_rng(seed)
    y, x = np.indices((H, W))
    panel = rng.integers(35, 196, size=(H//8, W//8))
    result = []
    for t in range(count):
        a = panel[(y + 2*t)//8 % (H//8), (x + 5*t)//8 % (W//8)]
        band = abs((x-3*t+y//3) % 221-96) < 11
        lum = np.where(band, 218, a + (x+y+3*t) % 9)
        cb = np.where(band, 74, 134+a//9)[::2, ::2]
        cr = np.where(band, 192, 123-a//7)[::2, ::2]
        result.append(np.concatenate([k.ravel() for k in (lum, cb, cr)]))
    return np.asarray(result, dtype='u1')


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
