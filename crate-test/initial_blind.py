# SPDX-License-Identifier: LGPL-2.1-or-later
"""Matched clean and interrupted deliveries on three independent animations."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

W, H, COUNT, BLOCK = 256, 144, 96, 1600
LOCK = Path(__file__).with_suffix('.sha256')


def bounce(t, limit):
    return abs(t % (2*limit)-limit)


def source(scene, phase, seed):
    """One independently seeded take per pair, with deliberately difficult clean edges."""
    y, x = np.indices((H, W), dtype='i4')
    rng = np.random.PCG64(seed)
    coarse = (rng.random_raw((31, 61)) % 97).astype('i4')-48
    dust = (rng.random_raw((H, W)) % 17).astype('i4')-8
    frames = np.empty((COUNT, W*H*3//2), dtype='u1')
    for i in range(COUNT):
        t = i+phase
        bg = coarse[((y+i//3)//6) % 31, ((x-i//2)//6) % 61]
        lum, cb, cr = 113+bg+dust, 131-bg//2, 127+bg//3

        def paint(mask, color):
            lum[mask], cb[mask], cr[mask] = color

        if scene == 'orbits':
            # A halo with a faint outer rim crosses a second object at a different rate.
            for k, color in enumerate(((209, 65, 44), (29, 201, 205))):
                u = x-68-bounce((5+2*k)*t+39*k, 120)
                v = y-52-bounce((2+k)*t+18*k, 40)
                r2 = u*u+v*v
                paint((r2 < 17**2) & (r2 >= 14**2), (147, 115, 154))
                paint((r2 < 13**2) & (r2 >= 6**2), color)
                paint((abs(u)+abs(v)) <= 3, (227, 117, 98))
        elif scene == 'ribbon':
            # Two fast waveforms with a deliberately asymmetric soft edge.
            for k, color in enumerate(((221, 33, 159), (36, 191, 48))):
                u = x+(3 if k else -4)*t
                v = y-49-13*k-bounce(u, 33)
                paint((v >= 3) & (v < 6), (131, 107, 155))
                paint((abs(v) < 3) & (u % 32 < 28), color)
        elif scene == 'shutters':
            # Louvers reverse direction while narrow reflective edges move out of phase.
            blade = x//23
            pos = bounce(4*t+blade*11, 64)
            v = y-pos-40
            paint((abs(v) <= 15) & (x % 23 < 19), (60, 188, 150))
            paint((abs(v) <= 2) & (x % 23 < 17), (213, 46, 69))
            paint((abs(v-10) <= 1) & (x % 23 < 20), (182, 83, 189))
        else:
            raise ValueError(scene)
        # Out-of-region diagonal motion gives the rest of the frame an independent clock.
        paint((y < 21) & ((x+2*y-3*t) % 41 < 12), (222, 98, 144))

        def half(a):
            return (a.reshape(H//2, 2, W//2, 2).sum(axis=(1, 3))+2)//4
        frames[i] = np.concatenate((lum.ravel(), half(cb).ravel(), half(cr).ravel()))
    assert len(set(map(bytes, frames))) == COUNT
    pcm = ((rng.random_raw((COUNT, BLOCK)) % 19001).astype('i4')-9500).astype('<i2')
    return frames, pcm


def cases():
    path = list(range(COUNT))
    y, x = np.indices((H, W))
    for s, scene in enumerate(('orbits', 'ribbon', 'shutters')):
        for k, (rate, offsets, crf) in enumerate((
                ('full', (0, 0), 25), ('paired', (0, 67), 29),
                ('full', (116, 0), 36), ('switch', (0, 103), 33))):
            seed = 419017+13*s+k
            src, pcm = source(scene, 11*k+2*s, seed)
            lookup = {bytes(frame): i for i, frame in enumerate(src)}
            ticks = [i for i in path if rate == 'full' or i % 3 != 1
                     or (rate == 'switch' and not 25 <= i < 72)]
            ids = ticks.copy()
            pts = [[offset+(1000*t+15)//30 for t in ts]
                   for offset, ts in zip(offsets, (path, ticks), strict=True)]
            sound = tuple(np.pad(pcm.ravel(), (offset*48, 0)) for offset in offsets)
            box = (46+2*k, 36+2*s, 208-2*k, 108-2*s)
            left, top, right, bottom = box
            area = (x >= left) & (x < right) & (y >= top) & (y < bottom)
            uv = area[::2, ::2].ravel()
            dose, planes = ((4, 'all'), (7, 'all'), (12, 'y'), (17, 'uv'))[(k+s) % 4]
            mask = np.concatenate(((area & (planes != 'uv')).ravel(),
                                   uv & (planes != 'y'), uv & (planes != 'y')))
            # Both deliveries use identical source, timing, audio, CRF and encoder settings.
            for active in (False, True):
                percent = dose if active else 0
                direction = (1 if (s+k//2) % 2 else -1) if active else 0
                span = [j for j, i in enumerate(ids) if 14 <= i < 81] if active else []
                holes = [span[len(span)//3], span[2*len(span)//3]] if active else []
                altered = [j for j in span if j not in holes]
                assert all(j-1 in altered and j+1 in altered for j in holes)
                retained = [j for j in altered if ids[j]+direction in ids]
                skipped = [j for j in altered if j not in retained]
                out = src[ids].copy()
                for j in altered:
                    i = ids[j]
                    a = src[i, mask].astype('i4')
                    b = src[i+direction, mask].astype('i4')
                    out[j, mask] = ((100-percent)*a+percent*b+50)//100
                observed = [lookup.get(bytes(v)) for v in out]
                assert observed == [None if j in altered else i for j, i in enumerate(ids)]
                assert len(set(map(bytes, out))) == len(ids)
                gold = [(i, j) for j, i in enumerate(observed) if i is not None]
                edit = (ticks[span[0]], ticks[span[-1]]+1, dose, direction, planes) if active else None
                kind = 'interrupted' if active else 'clean'
                spec = dict(scene=scene, case=f'{kind}_{rate}_{crf}', seed=seed, kind=kind,
                            cadence=rate, ids=ids, ticks=ticks, pts_ms=pts, crf=[21, crf],
                            direction=direction, percent=percent, box=box, audio='joint',
                            blend=edit, weights=[percent if j in altered else 0 for j in range(len(ids))],
                            burst=altered, span=span, holes=holes, retained=retained,
                            skipped=skipped, altered=altered, gold=gold)
                yield spec, (src, out), sound


def digest():
    h = sha256(b'initial-blind-v1 256x144 yuv420p 30Hz source 48k mono s16le cadence_verify.encode\n')
    for spec, video, sound in cases():
        h.update(json.dumps(spec, separators=(',', ':'), sort_keys=True).encode())
        for arr in (*video, *sound):
            h.update(sha256(arr.tobytes()).digest())
    return h.hexdigest()


def verify():
    actual = digest()
    if actual != LOCK.read_text().strip():
        raise ValueError('Initial confirmation digest mismatch')
    return actual


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    print(verify())
