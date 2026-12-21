# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unmixed display clocks, fine panning detail and simultaneous shot changes."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

W, H, COUNT, BLOCK = 256, 144, 96, 1600
LOCK = Path(__file__).with_suffix('.sha256')


def source(scene, seed, period):
    y, x = np.indices((H, W), dtype='i4')
    rng = np.random.PCG64(seed)
    tables = (rng.random_raw((3, 47, 91)) % 167).astype('i4') - 83
    code = (rng.random_raw((6, 173)) % 7).astype('i4')
    frames = np.empty((COUNT, W*H*3//2), 'u1')
    for i in range(COUNT):
        epoch = i//period
        tex = tables[epoch, ((y+epoch*13+i//4)//5) % 47, ((x+2*i+epoch*7)//4) % 91]
        lum, cb, cr = 122+tex, 128-tex//2, 126+tex//2

        def paint(mask, color):
            lum[mask], cb[mask], cr[mask] = color

        if scene == 'scores':
            # A staccato counter and a horizontal crawl over a moving background.
            paint((y >= 109) | (y < 22), (28, 163, 122))
            glyph = code[(y//3) % 6, ((x+5*i)//2) % 173]
            paint((y >= 116) & (y <= 133) & (glyph < 3), (217, 120, 133))
            paint((y < 19) & (x < 114), (89, 199, 60))
            clock = ((x//14 + i//3) % 8)*8 + y
            paint((x < 112) & (y < 17) & ((clock+x % 14) % 23 < 4), (233, 84, 146))
            paint((x > 179) & (x < 205) & (y > 39) & (y < 58), (148, 179, 33))
        elif scene == 'pan':
            # Narrow stripes move across the sampling grid and reverse direction.
            offset = abs((5*i) % 178 - 89)
            u, v = x+offset, y+abs(i % 54-27)
            paint(((u+v) % 17 <= 1) & (v % 18 < 12), (215, 61, 189))
            paint((u % 47 < 4) & (y < 95), (48, 192, 84))
            paint((v % 27 < 3) & (x > 80), (197, 163, 216))
        elif scene == 'strobe':
            # Real exposure excursions coincident on both decks, no mixing.
            gain = [100, 102, 99, 105, 100, 95, 92][i % 7]
            lum[:] = np.clip((lum*gain+50)//100, 16, 235)
            pulse = (i % 13 in (3, 4))
            for n in range(3):
                u = x-27-74*n-abs(((3+n)*i+9*n) % 68-34)
                v = y-25-abs(((7-n)*i+17*n) % 170-85)
                paint((abs(u) < 6) & (abs(v) < 12),
                      (228 if pulse else 36, 215-68*n, 39+76*n))
        else:
            raise ValueError(scene)

        def half(a):
            return (a.reshape(H//2, 2, W//2, 2).sum((1, 3))+2)//4
        frames[i] = np.concatenate((lum.ravel(), half(cb).ravel(), half(cr).ravel()))
    assert len(set(map(bytes, frames))) == COUNT
    pcm = ((rng.random_raw(COUNT*BLOCK) % 22031).astype('i4')-11015).astype('<i2')
    return frames, pcm


def cases():
    # Cut cadence straddles the fixed 43-frame encoder GOP. The switches
    # and tick omissions affect timing, never the retained source pictures.
    plans = [('full', 26, 42), ('full', 34, 43), ('full', 40, 44),
             ('half', 29, 44), ('switch', 35, 42), ('sparse', 38, 43)]
    for k, (rate, crf, period) in enumerate(plans):
        offsets = [(0, 0), (0, 67), (151, 0)][k % 3]
        ids = list(range(COUNT))
        if rate == 'half':
            ids = ids[1::2]
        elif rate == 'switch':
            ids = [i for i in ids if i < 21 or i >= 78 or
                   (i % 3 != 1 if i < 55 else i % 2 == 1)]
        elif rate == 'sparse':
            ids = [i for i in ids if i % 13 not in (2, 3, 7, 10)]
        pts = [[o+(1000*i+15)//30 for i in path] for o, path in
               zip(offsets, (range(COUNT), ids), strict=True)]
        for s, scene in enumerate(('scores', 'pan', 'strobe')):
            seed = 249991 + 91*k + s
            src, pcm = source(scene, seed, period)
            sound = tuple(np.pad(pcm, (48*o, 0)) for o in offsets)
            out = src[ids].copy()
            gold = [(i, j) for j, i in enumerate(ids)]
            assert all(np.array_equal(src[i], out[j]) for i, j in gold)
            spec = dict(scene=scene, case=f'clean_{rate}_{crf}', seed=seed, kind='clean',
                        cadence=rate, ids=ids, ticks=ids, pts_ms=pts, crf=[21, crf],
                        direction=0, percent=0, audio='joint', cut_interval=period,
                        boxes=[], blend=None, weights=[0]*len(ids), burst=[], span=[],
                        holes=[], retained=[], skipped=[], altered=[], gold=gold)
            yield spec, (src, out), sound
def digest():
    h = sha256(b'multi-clean-v1 256x144 yuv420p 30Hz source 48k mono s16le cadence_verify.encode\n')
    for spec, video, sound in cases():
        h.update(json.dumps(spec, separators=(',', ':'), sort_keys=True).encode())
        for arr in (*video, *sound):
            h.update(sha256(arr.tobytes()).digest())
    return h.hexdigest()


def verify():
    actual = digest()
    if actual != LOCK.read_text().strip():
        raise ValueError('Clean pressure digest mismatch')
    return actual


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    print(verify())
