# SPDX-License-Identifier: LGPL-2.1-or-later
"""Independent generated controls for blends involving a delivered neighbor.

Two source sequences, two delivery paths, three doses. The authored timeline
and pixel identities are fixed before encoding or measuring a matcher.
"""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

W, H, COUNT, BLOCK = 256, 144, 96, 1600
LOCK = Path(__file__).with_suffix('.sha256')


def needle(dx, dy, radius, phase):
    """Integer angular sweep around the perimeter of a diamond."""
    q, n = divmod(phase % 264, 66)
    u, v = ((66-n, n), (-n, 66-n), (n-66, -n), (n, n-66))[q]
    reach = dx*dx+dy*dy
    return ((reach <= radius*radius) & (reach >= 9) &
            (dx*u+dy*v > 0) & (abs(dx*v-dy*u) <= 104))


def source(scene):
    y, x = np.indices((H, W), dtype='i4')
    rng = np.random.PCG64(8621487 if scene == 'dials' else 4159183)
    grain = (rng.random_raw((H, W)) % 9).astype('i4')
    board = 50 + grain + 25*((x % 16 == 0) | (y % 12 == 0))
    if scene == 'dials':
        for cx, cy, radius in [(83, 72, 53), (198, 62, 32)]:
            d = (x-cx)**2 + (y-cy)**2
            board[d < radius**2] = 72
            board[abs(d-radius**2) < radius*2] = 152
            board[(d < radius**2) & ((x == cx) | (y == cy))] = 98
    knots = (rng.random_raw((3, 137)) % 31).astype('i4')-15
    frames = []
    for i in range(COUNT):
        lum = board.copy()
        cb, cr = np.full_like(lum, 131), np.full_like(lum, 122)
        if scene == 'dials':
            strokes = [(needle(x-83, y-72, 49, 3*i+19), (232, 42, 164)),
                       (needle(x-198, y-62, 28, 81-5*i), (197, 180, 38))]
        else:
            strokes = []
            for lane, color in enumerate(((204, 55, 125), (223, 165, 34), (167, 75, 215))):
                # Three independently moving traces on a fixed oscilloscope grid.
                cell, d = np.divmod(x+(3, -5, 7)[lane]*i, 8)
                k = knots[lane]
                z = ((8-d)*k[cell % len(k)]+d*k[(cell+1) % len(k)]+4)//8
                strokes.append((abs(y-24-48*lane-z) <= 1, color))
        for mask, color in strokes:
            lum[mask], cb[mask], cr[mask] = color

        def chroma(plane):
            return (plane.reshape(H//2, 2, W//2, 2).sum(axis=(1, 3))+2)//4
        frames.append(np.concatenate([lum.ravel(), chroma(cb).ravel(), chroma(cr).ravel()]))
    pictures = np.array(frames, dtype='u1')
    pcm = ((rng.random_raw((COUNT, BLOCK)) % 16001).astype('i4')-8000).astype('<i2')
    assert len(set(map(bytes, pictures))) == COUNT
    return pictures, pcm


def region(box):
    left, top, right, bottom = box
    y, x = np.indices((H, W))
    mask = (x >= left) & (x < right) & (y >= top) & (y < bottom)
    uv = mask[::2, ::2].ravel()
    return np.concatenate([mask.ravel(), uv, uv])


def cases():
    for scene, box in [('dials', (28, 18, 138, 126)), ('traces', (78, 48, 250, 96))]:
        src, pcm = source(scene)
        lookup = {bytes(v): i for i, v in enumerate(src)}
        mask = region(box)
        for cadence in ('steady', 'switch'):
            # The switch drops every other picture at first, returns to 30 Hz,
            # then removes four source ticks from both picture and sound.
            path = list(range(COUNT))
            if cadence == 'switch':
                del path[46:50]
            ticks = [t for t in range(len(path)) if cadence == 'steady' or t >= 28 or t % 2 == 0]
            ids = [path[t] for t in ticks]
            offset = 53 if cadence == 'switch' else 0
            pts = [[(1000*i+15)//30 for i in range(COUNT)],
                   [offset+(1000*t+15)//30 for t in ticks]]
            sound = (pcm.ravel(), np.pad(pcm[path].ravel(), (48*offset, 0)))
            for percent in (0, 7, 15):
                direction = 1 if (scene == 'dials') == (cadence == 'switch') else -1
                lo, hi = (47, 69) if cadence == 'switch' else (51, 73)
                altered = [j for j, t in enumerate(ticks) if percent and lo <= t < hi]
                right = src[ids].copy()
                for j in altered:
                    i = ids[j]
                    assert ids[j+direction] == i+direction
                    assert 33 <= abs(pts[1][j+direction]-pts[1][j]) <= 34
                    # Always sample the untouched neighbor, even in a long run.
                    a = src[i, mask].astype('i4')
                    b = src[i+direction, mask].astype('i4')
                    right[j, mask] = ((100-percent)*a + percent*b + 50)//100
                observed = [lookup.get(bytes(v)) for v in right]
                assert observed == [None if j in altered else i for j, i in enumerate(ids)]
                assert len(set(map(bytes, right))) == len(ids)
                gold = [(i, j) for j, i in enumerate(observed) if i is not None]
                label = f'{cadence}_{direction*percent:+d}' if percent else f'{cadence}_clean'
                spec = dict(scene=scene, case=label, ids=ids, ticks=ticks, pts_ms=pts,
                            cadence=cadence, direction=direction if percent else 0,
                            percent=percent, box=box, crf=[21, 31], audio='joint',
                            blend=(lo, hi, percent, direction, 'all') if percent else None,
                            altered=altered, gold=gold)
                yield spec, (src, right), sound


def digest():
    h = sha256(b'retained-v1 256x144 yuv420p 30Hz source 48k mono s16le cadence_verify.encode\n')
    for spec, video, sound in cases():
        h.update(json.dumps(spec, separators=(',', ':'), sort_keys=True).encode())
        for arr in (*video, *sound):
            h.update(sha256(arr.tobytes()).digest())
    return h.hexdigest()


def verify():
    actual = digest()
    if actual != LOCK.read_text().strip():
        raise ValueError('Retained neighbor controls differ from their recorded digest')
    return actual


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    print(verify())
