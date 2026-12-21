# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paired 2/1 cadence, retained and skipped donors, and a local two-tone logo."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

W, H, COUNT, BLOCK = 256, 144, 120, 1600
BOX = (36, 42, 200, 108)
LOCK = Path(__file__).with_suffix('.sha256')


def source(moving):
    """Two saturated opposing wedges travel over stationary or drifting weave."""
    rng = np.random.PCG64(7216049 + moving)
    y, x = np.indices((H, W), dtype='i4')
    cloth = (rng.random_raw((48, 71)) % 81).astype('i4')+74
    frames = []
    for i in range(COUNT):
        u = x+moving*(i*3//2)
        v = y+moving*(i//3)
        shade = cloth[(v//4) % 48, ((u+v//2)//5) % 71]
        shade = shade+12*(((u-2*v) % 23) < 4)
        # A direction change mirrors the logo. Opposite passes stay distinct.
        phase = (5*i+29) % 272
        cx = 50+abs(phase-136)
        cy = 54+abs((3*i+20) % 84-42)
        dx, dy = (x-cx)*(1 if phase >= 136 else -1), y-cy
        light = (dx >= -7) & (dx+2*abs(dy+2) <= 10)
        dark = (dx <= 7) & (-dx+2*abs(dy-2) <= 10)
        bright = light & (~dark | (dy < 0))
        lum = np.where(bright, 227, np.where(dark, 23, shade))
        cb = np.where(bright, 41, np.where(dark, 215, 94+shade//4))
        cr = np.where(bright, 210, np.where(dark, 39, 161-shade//4))
        def average(plane):
            return (plane.reshape(H//2, 2, W//2, 2).sum(axis=(1, 3))+2)//4
        frames.append(np.concatenate([lum.ravel(), average(cb).ravel(), average(cr).ravel()]))
    pictures = np.array(frames, dtype='u1')
    pcm = ((rng.random_raw((COUNT, BLOCK)) % 18001).astype('i4')-9000).astype('<i2')
    assert len(set(map(bytes, pictures))) == COUNT
    return pictures, pcm


def plans(moving):
    # Six paired opportunities per dose in the 2/1 sections. For earlier
    # donors select the second tick in a pair, for later donors the first.
    # Use the same random selection at each CRF to isolate encoder effects.
    rng = np.random.PCG64(180061+moving)
    starts = [t for t in range(3, 111, 3) if t not in (15, 18) and not 51 <= t <= 69]
    order = np.argsort(rng.random_raw(len(starts)), kind='stable')
    paired = {starts[int(idx)]: (7, 12, 15)[k//6] for k, idx in enumerate(order[:18])}
    for crf in (25, 29, 33, 36):
        yield 'clean', crf, 0, {}, []
        for direction in (-1, 1):
            doses = {t+int(direction < 0): q for t, q in paired.items()}
            # A short 30 Hz interval permits a run of consecutive same-side
            # retained donors that would be impossible under strict 2/1 timing.
            run = list(range(54, 66))
            doses.update(dict.fromkeys(run, 12))
            yield 'mixed', crf, direction, doses, run
            if crf == 29:
                # Keep one source direction through the sparse cadence. It
                # alternates between a retained and a skipped source picture.
                run = [t for t in range(21, 51) if t % 3 != 2]
                yield 'sustained', crf, direction, dict.fromkeys(run, 7), run


def cases():
    path = list(range(COUNT))
    del path[18:24]
    ticks = [t for t in range(len(path)) if 51 <= t < 69 or t % 3 != 2]
    ids = [path[t] for t in ticks]
    pts = [[(1000*t+15)//30 for t in range(COUNT)],
           [71+(1000*t+15)//30 for t in ticks]]
    left, top, right, bottom = BOX
    y, x = np.indices((H, W))
    mask = (x >= left) & (x < right) & (y >= top) & (y < bottom)
    uv = mask[::2, ::2].ravel()
    mask = np.concatenate([mask.ravel(), uv, uv])
    for moving, scene in enumerate(('pennant', 'weave')):
        src, pcm = source(moving)
        lookup = {bytes(frame): i for i, frame in enumerate(src)}
        sound = (pcm.ravel(), np.pad(pcm[path].ravel(), (71*48, 0)))
        for kind, crf, direction, doses, run in plans(moving):
            weights = [doses.get(t, 0) for t in ticks]
            altered = [j for j, weight in enumerate(weights) if weight]
            burst = [ticks.index(t) for t in run]
            retained = [j for j in altered if ids[j]+direction in ids]
            skipped = [j for j in altered if j not in retained]
            assert len(altered) == len(doses)
            if burst:
                assert burst == list(range(burst[0], burst[0]+len(burst)))
            if kind == 'mixed':
                assert len(retained) == 30 and not skipped and len(burst) == 12
                assert sorted(weights[j] for j in altered if j not in burst) == [7]*6+[12]*6+[15]*6
            if kind == 'sustained':
                assert altered == burst and len(retained) == len(skipped) == 10
                assert all((j in retained) != (j+1 in retained) for j in burst[:-1])
            assert all(ids[j+direction] == ids[j]+direction for j in retained)
            assert all(abs(pts[1][j+direction]-pts[1][j]) in (33, 34) for j in retained)
            assert all(abs(pts[1][j+direction]-pts[1][j]) in (66, 67) for j in skipped)
            out = src[ids].copy()
            for j in altered:
                i, weight = ids[j], weights[j]
                assert 0 <= i+direction < COUNT
                a = src[i, mask].astype('i4')
                b = src[i+direction, mask].astype('i4')
                out[j, mask] = ((100-weight)*a+weight*b+50)//100
            observed = [lookup.get(bytes(frame)) for frame in out]
            assert observed == [None if j in altered else i for j, i in enumerate(ids)]
            assert len(set(map(bytes, out))) == len(ids)
            gold = [(i, j) for j, i in enumerate(observed) if i is not None]
            percent = dict(clean=0, mixed=None, sustained=7)[kind]
            edit = (ticks[altered[0]], ticks[altered[-1]]+1, percent, direction, 'all') if altered else None
            # In mixed cases the edit tuple is an envelope. weights is the
            # per-delivery truth, including unmodified gaps inside the envelope.
            spec = dict(scene=scene, case=f'{kind}_{direction:+d}_{crf}', kind=kind,
                        cadence='paired', ids=ids, ticks=ticks, pts_ms=pts, crf=[21, crf],
                        box=BOX, percent=percent, direction=direction, audio='joint',
                        blend=edit, weights=weights, burst=burst, retained=retained,
                        skipped=skipped, altered=altered, gold=gold)
            yield spec, (src, out), sound


def digest():
    h = sha256(b'retained-mixed-v1 256x144 yuv420p 30Hz source 48k mono s16le cadence_verify.encode\n')
    for spec, video, sound in cases():
        h.update(json.dumps(spec, separators=(',', ':'), sort_keys=True).encode())
        for arr in (*video, *sound):
            h.update(sha256(arr.tobytes()).digest())
    return h.hexdigest()


def verify():
    actual = digest()
    if actual != LOCK.read_text().strip():
        raise ValueError('Mixed cadence fixture digest mismatch')
    return actual


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    print(verify())
