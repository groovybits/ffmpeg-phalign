# SPDX-License-Identifier: LGPL-2.1-or-later
"""Camera exposure controls made from analytic shapes. No source files required."""
from functools import lru_cache
from hashlib import sha256
import json
from math import cos, sin
import subprocess

import numpy as np


def plans():
    for scene in ('pan', 'quiet', 'parallax', 'court', 'readout'):
        larger = scene in ('court', 'readout')
        width, height, count, cut = (256, 144, 72, 27) if larger else (192, 112, 84, 42)
        hz = {'court': 25, 'parallax': 24}.get(scene, 30)
        for case in ('shared', 'opposite', 'opposite-avc', 'matched-avc', 'trim-avc',
                     'splice', 'recover', 'clock-step', 'opposite-jitter', 'different'):
            if larger and case in ('different', 'opposite-jitter'):
                continue
            # Exposures are identified by integer ticks on a source clock
            # twice as fast as the rendered output. Each shot has a new ID range.
            left = list(range(0, 2 * count, 2))
            right = left.copy()
            if case.startswith('opposite'):
                right = [t + 1 for t in left]
            elif case == 'trim-avc':
                right = left[9:]
            elif case in ('splice', 'recover'):
                left = [t + (1000 if i >= cut else 0) for i, t in enumerate(left)]
                right = [t + int((i >= cut) == (case == 'splice')) for i, t in enumerate(left)]
            elif case == 'different':
                right = [t + 2000 for t in left]
            pts = [[(i * 1000 + hz // 2) // hz for i in range(len(deck))]
                   for deck in (left, right)]
            if case == 'clock-step':
                pts[1] = [t + 123 + 117 * (i >= count // 2) for i, t in enumerate(pts[1])]
            elif case == 'opposite-jitter':
                pts[1] = [t + (0, 3, -1, 2, -2)[i % 5] for i, t in enumerate(pts[1])]
            crf = None
            if case.endswith('-avc') or case in ('splice', 'recover'):
                crf = 32 if larger else 28
            yield dict(id=scene + '-' + case, scene=scene, case=case, size=(width, height),
                       rate=hz, labels=(left, right), pts=pts, crf=crf)


def truth(plan):
    a, b = plan['labels']
    assert all(len(set(side)) == len(side) for side in (a, b))
    return {(i, j) for i, src in enumerate(a) for j, dst in enumerate(b) if src == dst}


def field(scene, xx, yy, width, height, shot, t):
    """Three motion scales, including a small object on a fixed background."""
    speed = {'pan': 1., 'quiet': 0., 'parallax': 0.52}[scene]
    sign = -1 if shot == 1 else 1
    u = xx + speed * sign * (.83*t + 4.2*sin(t*.075) + 2.13*sin(t*.138)) + shot*73
    v = yy + speed * (3.8*cos(t*.052) + .119*t) + shot*33
    y = 118 + 22*np.sin(.15*u + .065*v) + 13*np.cos(.27*v - .023*u) + 17*np.cos(.094*u - .127*v)
    y += 19*np.sin(.048*u + .027*v + .003*u*v) + 8*np.sin(.224*u + .309*v)
    c, d = 130 + 15*np.sin(.066*u + .057*v), 118 + 14*np.cos(.063*v - .04*u)
    for n in range(1 if scene == 'quiet' else 4):
        f = n*.91 + shot*2.15
        x0 = width*(.48 + .335*sin(t*(.022 + .005*n) + f) + .042*sin(t*.112 + f))
        y0 = height*(.50 + .26*cos(t*(.039 + .003*n) + f) + .038*sin(t*.128 + f))
        r = 7 if scene == 'quiet' else 13 + n*3
        dx, dy = xx - x0, yy - y0
        inside = (dx*dx + dy*dy < r*r) if n%2 == 0 else (np.abs(dx) < r) & (np.abs(dy) < r*.54)
        value = (178 if n%2 == 0 else 64) + 13*np.sin(.32*dx + .23*dy) + 9*np.cos(.08*t + n + .13*dy)
        y[inside], c[inside], d[inside] = value[inside], 74 + n*23, 188 - n*25
    return y, c, d


def scene2(scene, xx, yy, width, height, shot, t):
    phase = shot*1.73
    if scene == 'court':
        u, v = xx + 1.33*t + 11*cos(.057*t + phase) + 88*shot, yy + 4*sin(.08*t + phase)
        y = 92 + 9*np.sin(.07*u) + 13*((u//34).astype(int)%2) + 4*np.cos(.57*v + .34*u)
        c, d = 92 + 8*np.sin(.08*u), 95 + 6*np.cos(.12*v)
        y[(np.abs(v-31) < 1.6) | (np.abs(v-116) < 1.7) | ((u%115) < 3)] = 185
        for r in range(10):
            x0 = 27 + 43*(r//2) + 14*cos(.063*t + r + phase) + .17*t
            y0 = 64 + 26*((r%2) - .5) + 18*sin(.053*t + r*1.23 + phase)
            mask = ((xx-x0)**2/16 + (yy-y0)**2/55) < 1
            y[mask] = 195 if r%2 else 43
            c[mask], d[mask] = (70, 165) if r%2 else (194, 93)
        ball = (xx - width*(.5 + .38*cos(.057*t + phase)))**2
        ball += (yy - height*(.5 + .22*sin(.094*t + phase)))**2
        y[ball < 12] = 222
    else:
        u, v = xx - 128, yy - 69
        radius = np.hypot(u, v)
        y = 39. + 9*np.cos(.038*xx + phase) + 7*np.sin(.091*yy)
        y[(xx%20 == 0) | (yy%20 == 0)] += 23
        c, d = np.full_like(y, 119.), np.full_like(y, 137.)
        for r in [26, 47, 59]:
            y[np.abs(radius-r) < 1.3] = 135
        theta = .031*t + .2*cos(.058*t) + phase
        needle = ((np.abs(v*cos(theta) + u*sin(theta)) < 1.8)
                  & (u*cos(theta) - v*sin(theta) > 0) & (radius < 58))
        y[needle], c[needle], d[needle] = 212, 91, 181
        y[(yy>116) & (yy<=122) & (xx>13) & (xx<15+170*abs(sin(.017*t+.08+phase)))] = 163
    return y, c, d


@lru_cache(maxsize=1)
def renderer(scene, width, height):
    yy, xx = np.mgrid[:height, :width]
    draw = scene2 if scene in ('readout', 'court') else field

    @lru_cache(maxsize=384)
    def frame(tick):
        y, cb, cr = draw(scene, xx, yy, width, height, *divmod(tick, 1000))
        return b''.join(np.clip(np.rint(p), 16, 235).astype(np.uint8).tobytes()
                        for p in (y, cb[::2, ::2], cr[::2, ::2]))
    return frame


def invoke(cmd, data=b''):
    return subprocess.run(cmd, input=data, stdout=subprocess.PIPE, timeout=45, check=True).stdout


def assemble(plan, root):
    w, h = plan['size']
    frame = renderer(plan['scene'], w, h)
    ids = set().union(*plan['labels'])
    assert len({sha256(frame(i)).digest() for i in ids}) == len(ids)
    decks, decoded = [], []
    common = ['ffmpeg', '-v', 'error', '-nostdin', '-threads', '1', '-filter_threads', '1']
    for k, labels in enumerate(plan['labels']):
        path = root / f'{k}.mkv'
        decks.append(path)
        raw = b''.join(frame(i) for i in labels)
        pts = plan['pts'][k]
        expr = '+'.join(f'{t}*eq(N\\,{i})' for i, t in enumerate(pts))
        codec = ['-c:v', 'ffv1', '-level', '3', '-threads', '1']
        if k and plan['crf']:
            codec = ['-c:v', 'libx264', '-preset', 'fast', '-crf', str(plan['crf']),
                     '-g', '29', '-bf', '2', '-threads', '1']
        invoke(common + ['-f', 'rawvideo', '-s', f'{w}x{h}', '-pix_fmt', 'yuv420p',
                         '-r', str(plan['rate']), '-i', 'pipe:0', '-vf', 'settb=1/1000,setpts='+expr,
                         '-color_range', 'tv', '-fps_mode', 'passthrough', '-enc_time_base', '1:1000',
                         *codec, path], raw)
        got = json.loads(invoke(['ffprobe', '-v', 'error', '-threads', '1', '-select_streams', 'v:0',
                                 '-show_entries', 'frame=pts:stream=time_base', '-of', 'json', path]))
        assert got['streams'][0]['time_base'] == '1/1000'
        assert [f['pts'] for f in got['frames']] == pts
        plain = invoke(common + ['-i', path, '-fps_mode', 'passthrough',
                                 '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'])
        size = w*h*3//2
        assert len(plain) == size*len(labels)
        if not (k and plan['crf']):
            assert plain == raw
        decoded.append([plain[i:i+size] for i in range(0, len(plain), size)])
    return decks, decoded
