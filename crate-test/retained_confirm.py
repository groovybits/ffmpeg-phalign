# SPDX-License-Identifier: LGPL-2.1-or-later
"""Frozen paired-cadence confirmation on a segmented display and flipping tiles."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

W, H, COUNT, BLOCK = 256, 144, 114, 1600
LOCK = Path(__file__).with_suffix('.sha256')


def display(y, x):
    """Render three seven-segment lamps with a stationary bezel and a full-rate counter."""
    segments = ('abcdef', 'bc', 'abdeg', 'abcdg', 'bcfg',
                'acdfg', 'acdefg', 'abc', 'abcdefg', 'abcdfg')
    box = (abs(x-127) <= 106) & (abs(y-72) <= 55)
    plate = np.where(box, 59+((x+3*y) % 5), 102+((2*x-y) % 23))
    masks = []
    for cx in (61, 127, 193):
        u, v = x-cx, y-72
        horizontal = abs(u) < 16
        corner = abs(abs(v)-17) < 14
        masks.append(dict(a=horizontal & (abs(v+34) < 4),
                          b=corner & (v < 0) & (abs(u-18) < 4),
                          c=corner & (v > 0) & (abs(u-18) < 4),
                          d=horizontal & (abs(v-34) < 4),
                          e=corner & (v > 0) & (abs(u+18) < 4),
                          f=corner & (v < 0) & (abs(u+18) < 4),
                          g=horizontal & (abs(v) < 4)))
    for i in range(COUNT):
        lum = plate.copy()
        cb, cr = np.full_like(lum, 135), np.full_like(lum, 124)
        for digit, group in zip(f'{i+327:03d}', masks, strict=True):
            for name, region in group.items():
                active = name in segments[int(digit)]
                lum[region], cb[region], cr[region] = (221, 40, 69) if active else (30, 191, 207)
        yield lum, cb, cr


def tiles(y, x):
    """A mosaic of turning squares exposes a fine-grained moving surface."""
    rng = np.random.PCG64(1871342)
    fine = (rng.random_raw((173, 293)) % 57).astype('i4')-28
    broad = (rng.random_raw((53, 83)) % 69).astype('i4')-34
    col, row = x//24, y//24
    for i in range(COUNT):
        u, v = x+2*i, y-i
        grain = fine[v % 173, u % 293]
        field = broad[(v//4) % 53, (u//4) % 83]
        phase = (3*i+col*7+row*11) % 44
        side = phase < 22
        edge = abs(phase % 22-11)
        panel = (abs(x % 24-11) < edge) & (abs(y % 24-11) <= 9)
        lum = np.where(panel, np.where(side, 215, 29), 118+grain+field)
        cb = np.where(panel, np.where(side, 52, 186), 135+field//2)
        cr = np.where(panel, np.where(side, 185, 41), 122-grain//2)
        yield lum, cb, cr


def source(scene):
    y, x = np.indices((H, W), dtype='i4')
    def subsample(a):
        return (a.reshape(H//2, 2, W//2, 2).sum(axis=(1, 3))+2)//4
    render = {'display': display, 'tiles': tiles}[scene]
    frames = [np.concatenate((luma.ravel(), subsample(u).ravel(), subsample(v).ravel()))
              for luma, u, v in render(y, x)]
    src = np.array(frames, dtype='u1')
    assert len(set(map(bytes, src))) == COUNT
    rng = np.random.PCG64(3853303 if scene == 'display' else 9923012)
    pcm = ((rng.random_raw((COUNT, BLOCK)) % 18001).astype('i4')-9000).astype('<i2')
    return src, pcm


def cases():
    path = list(range(COUNT))
    del path[33:36]
    # Keep presentation ticks 0, 2, 3, 5, 6, ... across the A/V splice.
    ticks = [t for t in range(len(path)) if t % 3 != 1]
    ids = [path[t] for t in ticks]
    pts = [[83+(1000*i+15)//30 for i in range(COUNT)], [(1000*t+15)//30 for t in ticks]]
    y, x = np.indices((H, W))
    for s, (scene, box) in enumerate([('display', (166, 32, 222, 112)),
                                      ('tiles', (74, 26, 166, 118))]):
        src, pcm = source(scene)
        lookup = {bytes(v): i for i, v in enumerate(src)}
        sound = (np.pad(pcm.ravel(), (83*48, 0)), pcm[path].ravel())
        left, top, right, bottom = box
        mask = (x >= left) & (x < right) & (y >= top) & (y < bottom)
        uv = mask[::2, ::2].ravel()
        mask = np.concatenate((mask.ravel(), uv, uv))
        for level, crf in enumerate((27, 38)):
            for dose in (0, -7, 7, -12, 12):
                direction = (dose > 0)-(dose < 0)
                percent = abs(dose)
                # The clean picture sits between two altered ones. Its putative
                # contributor in the same direction is a retained source tick.
                span = list(range(23, 65)) if dose else []
                interrupt = dose and (s+level+(percent == 12)+(dose > 0)) % 2 == 1
                holes = [45 if dose > 0 else 44] if interrupt else []
                altered = [j for j in span if j not in holes]
                retained = [j for j in altered if ids[j]+direction in ids]
                skipped = [j for j in altered if j not in retained]
                weights = [percent if j in altered else 0 for j in range(len(ids))]
                if span:
                    assert len(retained)+len(holes) == len(skipped) == 21
                    assert all(j-1 in altered and j+1 in altered for j in holes)
                    assert all(ids[j+direction] == ids[j]+direction for j in retained+holes)
                    assert all(abs(pts[1][j+direction]-pts[1][j]) in (33, 34) for j in retained+holes)
                    assert all(abs(pts[1][j+direction]-pts[1][j]) in (66, 67) for j in skipped)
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
                kind = 'interrupted' if holes else 'sustained' if dose else 'clean'
                # The interval is the full envelope. weights is exact at each tick.
                edit = (ticks[span[0]], ticks[span[-1]]+1, percent, direction, 'all') if span else None
                spec = dict(scene=scene, case=f'{kind}_{dose:+d}_{crf}', kind=kind,
                            cadence='paired', ids=ids, ticks=ticks, pts_ms=pts, crf=[21, crf],
                            direction=direction, percent=percent, box=box, audio='joint',
                            blend=edit, weights=weights, burst=altered, span=span, holes=holes,
                            retained=retained, skipped=skipped, altered=altered, gold=gold)
                yield spec, (src, out), sound


def digest():
    h = sha256(b'retained-confirm-v1 256x144 yuv420p 30Hz source 48k mono s16le cadence_verify.encode\n')
    for spec, video, sound in cases():
        h.update(json.dumps(spec, separators=(',', ':'), sort_keys=True).encode())
        for arr in (*video, *sound):
            h.update(sha256(arr.tobytes()).digest())
    return h.hexdigest()


def verify():
    actual = digest()
    if actual != LOCK.read_text().strip():
        raise ValueError('Retained confirmation digest mismatch')
    return actual


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    print(verify())
