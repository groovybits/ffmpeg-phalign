# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated cadence, local temporal mixtures, short cuts and independent clocks."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

W, H, COUNT, BLOCK = 256, 144, 108, 1600
LOCK = Path(__file__).with_suffix('.sha256')


def original(moving):
    """A travelling contact passes over foil. The rollers advance at independent rates."""
    rng = np.random.PCG64(4765186 + moving)
    yy, xx = np.indices((H, W), dtype='i4')
    grain = (rng.random_raw((33, 81)) % 123).astype('i4')
    result = []
    for i in range(COUNT):
        # A mechanically coupled belt above a 2:1, then 3:2 feed.
        tick = i//2 if i < 54 else 27+(i-54)*2//3
        travel = tick if moving else min(10, tick)+max(0, tick-54)
        x = xx + np.where(yy < 35, -4*travel, 3*travel)
        foil = 45 + grain[((yy+travel)//6) % 33, ((x+yy//3)//5) % 81]
        tooth = (yy < 35) & ((x+2*yy) % 44 < 9)
        bed = np.where(tooth, 203, foil)
        pos = 54 + (i*7 % 145)
        height = 61 + abs((i*3 % 48)-24)
        dx, dy = xx-pos, yy-height
        tip = (dx+dy)**2 + (dx-dy)**2//3 < 35
        rim = tip & (dx+2*dy < 0)
        noise = (rng.random_raw(yy.shape) % (7 if moving else 3)).astype('i4')
        y = np.where(tip, np.where(rim, 20, 226), bed) + noise
        cb = np.where(tip, 204, 105+bed//6)
        cr = np.where(tip, 42, 170-bed//4)
        result.append(np.concatenate((y.ravel(), cb[::2, ::2].ravel(), cr[::2, ::2].ravel())))
    frames = np.array(result, dtype='u1')
    assert len(set(map(bytes, frames))) == COUNT
    pcm = ((rng.random_raw((2*COUNT, BLOCK)) % 20001).astype('i4') - 10000).astype('<i2')
    return frames, pcm


def designs():
    ids = list(range(COUNT))
    # Each list is a source edit path on a 30 Hz clock. Keep lists select
    # delivered timestamps from that path, leaving the audio duration intact.
    cut = ids[:42]+ids[47:]
    repeat = ids[:70]+ids[21:27]+ids[70:]
    twice = ids[:20]+ids[24:72]+ids[75:]
    hold = ids[:41]+[40]*4+ids[41:]
    def cadence(n, phase):
        return [t for t in range(n) if (t % 2 == phase if t < 34 else
                t % 3 != phase if t < 77 else True)]
    # delivery name, path, kept ticks, temporal edit, leading PCM in ms,
    # target CRF, audio. Local mixtures affect the contact, never the full frame.
    yield 'switch', ids, cadence(COUNT, 0), None, (0, 0), 32, 'joint'
    yield 'inverse', ids, [i for i in ids if (i%3 != 1 if i < 42 else i%2 == 1)], None, (140, 0), 36, 'joint'
    yield 'splice', cut, cadence(len(cut), 1), (42, 59, 7, 1, 'all'), (0, 87), 29, 'joint'
    yield 'replay', repeat, list(range(len(repeat))), None, (0, 0), 36, 'replace'
    yield 'hold', hold, list(range(len(hold))), (46, 62, 17, -1, 'uv'), (0, 120), 31, 'joint'
    yield 'two_cuts', twice, cadence(len(twice), 0), (66, 86, 13, -1, 'y'), (73, 0), 34, 'clean'
    yield 'local', ids, ids, (12, 97, 5, 1, 'all'), (0, 0), 28, 'joint'
    yield 'ramp', ids, cadence(COUNT, 1), (29, 66, 25, 1, 'all'), (0, 109), 37, 'silent'


def mix(row, other, percent, planes):
    # The mask is fixed in display coordinates. Only a 56-line band is edited.
    for k, (start, scale) in enumerate(((0, 1), (W*H, 2), (W*H*5//4, 2))):
        if (planes == 'y' and k) or (planes == 'uv' and k == 0):
            continue
        w, h = W//scale, H//scale
        def band(frame):
            a = frame[start:start+w*h].reshape(h, w)
            return a[44//scale:100//scale, 42//scale:212//scale]
        target = band(row)
        target[:] = ((100-percent)*target.astype('u2') + percent*band(other).astype('u2') + 50)//100


def cases():
    for moving, scene in enumerate(('contact', 'rollers')):
        src, sound = original(moving)
        by_frame = {bytes(frame): i for i, frame in enumerate(src)}
        for name, path, ticks, edit, offsets, crf, audio in designs():
            ids = [path[t] for t in ticks]
            right = src[ids]
            altered = []
            if edit:
                lo, hi, peak, shift, planes = edit
                for j, t in enumerate(ticks):
                    if lo <= t < hi:
                        weight = 4 + (peak-4)*(t-lo)//(hi-lo-1) if name == 'ramp' else peak
                        mix(right[j], src[ids[j]+shift], weight, planes)
                        altered.append(j)
            observed = [by_frame.get(bytes(frame)) for frame in right]
            assert observed == [None if j in altered else i for j, i in enumerate(ids)]
            counts = Counter(observed)
            gold = [(i, j) for j, i in enumerate(observed) if i is not None and counts[i] == 1]
            assert all(i < COUNT for i in ids)
            if audio == 'replace':
                track = sound[COUNT:COUNT+len(path)]
                if len(track) < len(path):
                    track = np.vstack((track, np.zeros((len(path)-len(track), BLOCK), dtype='<i2')))
            elif audio == 'silent':
                track = np.zeros((len(path), BLOCK), dtype='<i2')
            elif audio == 'clean':
                track = sound[:COUNT]
            else:
                track = sound[path]
            pcm = tuple(np.pad(v.ravel(), (offset*48, 0)) for v, offset in
                        zip((sound[:COUNT], track), offsets, strict=True))
            pts = [[offset+(1000*t+15)//30 for t in points]
                   for points, offset in zip((range(COUNT), ticks), offsets, strict=True)]
            spec = dict(scene=scene, case=name, pts_ms=pts, crf=[21, crf], ids=ids,
                        altered=altered, gold=gold, audio=audio, blend=edit)
            yield spec, (src, right), pcm


def digest():
    h = sha256(b'cadence-v1 yuv420p 256x144 x264 veryfast one thread GOP 43 sc_threshold=0 mono 48k s16le\n')
    for spec, frames, sound in cases():
        h.update(json.dumps(spec, sort_keys=True, separators=(',', ':')).encode())
        for a in (*frames, *sound):
            h.update(sha256(a.tobytes()).digest())
    return h.hexdigest()


def verify():
    actual = digest()
    if actual != LOCK.read_text().strip():
        raise ValueError('Cadence fixture digest mismatch')
    return actual


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    print(verify())
