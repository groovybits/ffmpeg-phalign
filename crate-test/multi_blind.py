# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paired intact and mixed deliveries. Separate moving objects, disjoint masks."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

W, H, COUNT, BLOCK = 256, 144, 96, 1600
LOCK = Path(__file__).with_suffix('.sha256')
BOXES = ((12, 10, 116, 68), (146, 16, 246, 64),
         (20, 82, 114, 140), (138, 78, 240, 134))
PALETTE = ((218, 40, 194), (46, 218, 54), (167, 203, 212), (61, 54, 196))


def swing(t, r):
    return abs(t % (2*r) - r)


def source(scene, seed):
    """Render assets using integers. The background and each panel move independently."""
    rng = np.random.PCG64(seed)
    y, x = np.indices((H, W), dtype='i4')
    grain = (rng.random_raw((41, 83)) % 111).astype('i4') - 55
    phase = (rng.random_raw(4) % 1009).astype('i4')
    frames = np.empty((COUNT, W*H*3//2), 'u1')
    grids = [np.indices((b-t, r-l), dtype='i4') for l, t, r, b in BOXES]
    for i in range(COUNT):
        field = grain[((y+i//3)//5) % 41, ((x-3*i+y//6)//4) % 83]
        planes = [115+field, 128+field//3, 132-field//2]
        for k, ((l, t, r, b), (v, u)) in enumerate(zip(BOXES, grids, strict=True)):
            width, height = r-l, b-t
            z = i*(1 if k in (0, 3) else -1) + int(phase[k])
            q = (3+k)*z
            dx = u-11-swing(q, width-22)
            dy = v-10-swing((2*k+3)*z, height-20)
            if scene == 'piston':
                # Staggered plungers with a reflective leading edge.
                depth = 6+swing(q+19*(u//18), height-16)
                active = (u % 18 < 12) & (v <= depth)
                edge = active & (depth-v < 3)
            elif scene == 'compass':
                # Two discrete shapes on orthogonal paths inside each tile.
                active = ((abs(dx) <= 9) & (abs(v-height//3) < 10-abs(dx))) | (
                    (abs(dy) < 6) & (abs(u-2*width//3) < 14))
                edge = active & ((u+2*v) % 13 < 3)
            elif scene == 'lattice':
                # Counter-rotating slats and short shadows.
                a = (2*u-v+q) % 31
                c = (3*v+u-q//2) % 37
                active = (a < 11) ^ (c < 9)
                edge = active & ((a < 3) | (c < 3))
            elif scene == 'parcel':
                path = (u+q+13*(v//16)) % (29+2*k)
                active = (v % 16 < 11) & (path < 16)
                edge = active & ((path < 2) | (v % 16 < 3))
            else:
                raise ValueError(scene)
            for p, plane in enumerate(planes):
                tile = plane[t:b, l:r]
                tile[active] = PALETTE[k][p]
                tile[edge] = PALETTE[(k+1) % 4][p]

        def half(a):
            return (a.reshape(H//2, 2, W//2, 2).sum((1, 3))+2)//4
        frames[i] = np.concatenate((planes[0].ravel(), half(planes[1]).ravel(),
                                    half(planes[2]).ravel()))
    assert len(set(map(bytes, frames))) == COUNT
    pcm = ((rng.random_raw(COUNT*BLOCK) % 25001).astype('i4')-12500).astype('<i2')
    return frames, pcm


def cases():
    plans = [('full', 24, (0, 0)), ('full', 35, (53, 0)),
             ('irregular', 30, (0, 97)), ('transition', 32, (117, 0))]
    for k, (cadence, quality, offsets) in enumerate(plans):
        ids = list(range(COUNT))
        if cadence == 'irregular':
            ids = [i for i in ids if i % 11 not in (2, 5, 6, 9)]
        if cadence == 'transition':
            ids = [i for i in ids if i < 22 or i >= 76 or
                   (i % 2 == 0 if i < 48 else i % 3 != 2)]
        pts = [[o+(1000*i+15)//30 for i in indices] for o, indices in
               zip(offsets, (range(COUNT), ids), strict=True)]
        for s, scene in enumerate(('piston', 'compass', 'lattice', 'parcel')):
            seed = 163983 + k*101 + s
            src, pcm = source(scene, seed)
            sound = tuple(np.pad(pcm, (48*offset, 0)) for offset in offsets)
            lookup = {bytes(frame): i for i, frame in enumerate(src)}
            dose, planes = [(4, 'all'), (7, 'all'), (12, 'y'), (17, 'uv')][(s+k) % 4]
            # At least one tile always distracts without sharing the mixture.
            regions = [BOXES[(s+k+p) % 4] for p in ((0, 2) if k % 2 else (0, 1, 3))]
            area = np.zeros((H, W), dtype=bool)
            for l, t, r, b in regions:
                area[t:b, l:r] = True
            uv = area[::2, ::2].ravel() & (planes != 'y')
            mask = np.concatenate((area.ravel() & (planes != 'uv'), uv, uv))
            for active in (False, True):
                direction = (1 if (s+k//2) % 2 else -1) if active else 0
                span = [j for j, i in enumerate(ids) if 9 <= i < 86] if active else []
                holes = [span[m*len(span)//4] for m in (1, 2, 3)] if active else []
                altered = [j for j in span if j not in holes]
                assert all(j-1 in altered and j+1 in altered for j in holes)
                retained = [j for j in altered if ids[j]+direction in ids]
                skipped = [j for j in altered if ids[j]+direction not in ids]
                out = src[ids].copy()
                for j in altered:
                    i = ids[j]
                    a, b = src[i, mask].astype('i4'), src[i+direction, mask].astype('i4')
                    out[j, mask] = ((100-dose)*a+dose*b+50)//100
                observed = [lookup.get(bytes(row)) for row in out]
                assert observed == [None if j in altered else i for j, i in enumerate(ids)]
                assert len(set(map(bytes, out))) == len(ids)
                gold = [(i, j) for j, i in enumerate(observed) if i is not None]
                edit = (ids[span[0]], ids[span[-1]]+1, dose, direction, planes) if active else None
                kind = 'interrupted' if active else 'clean'
                spec = dict(scene=scene, case=f'{kind}_{cadence}_{quality}', seed=seed, kind=kind,
                            cadence=cadence, ids=ids, ticks=ids, pts_ms=pts, crf=[21, quality],
                            direction=direction, percent=dose if active else 0, audio='joint',
                            boxes=regions, blend=edit, weights=[dose if j in altered else 0
                                                              for j in range(len(ids))],
                            burst=altered, span=span, holes=holes, retained=retained,
                            skipped=skipped, altered=altered, gold=gold)
                yield spec, (src, out), sound


def digest():
    h = sha256(b'multi-blind-v1 256x144 yuv420p 30Hz source 48k mono s16le cadence_verify.encode\n')
    for spec, video, sound in cases():
        h.update(json.dumps(spec, separators=(',', ':'), sort_keys=True).encode())
        for arr in (*video, *sound):
            h.update(sha256(arr.tobytes()).digest())
    return h.hexdigest()


def verify():
    actual = digest()
    if actual != LOCK.read_text().strip():
        raise ValueError('Multiple region confirmation digest mismatch')
    return actual


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    print(verify())
