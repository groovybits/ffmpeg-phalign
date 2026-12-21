# SPDX-License-Identifier: LGPL-2.1-or-later
"""Independent replay controls on a small moving target over a fixed mosaic."""
import numpy as np

NAMES = ('clean', 'adjacent', 'spaced', 'twins', 'six', 'five', 'lookalike',
         'unequal', 'unrelated', 'seventy')
RATES = (28, 36)


def target(t):
    # A descending zigzag. The vertical position makes each pass distinct.
    return 12+t, 29+6*abs((t+7) % 60-30)


def sequence(seed):
    rng = np.random.default_rng(seed)
    cells = rng.integers(49, 176, (18, 32))
    mosaic = cells.repeat(8, axis=0).repeat(8, axis=1)
    frames = []
    for t in range(120):
        luma = mosaic.copy()
        # Different moving slates before and after the central stationary set.
        if t < 12:
            luma = np.roll(luma, 7*t, axis=0)
            luma[11:33, 16*t:16*t+52] = 205
        elif t >= 108:
            luma = np.roll(luma, 5*t, axis=1)
            luma[92:130, 190-15*(t-108):242-15*(t-108)] = 29
        else:
            row, col = target(t)
            luma[row:row+11, col:col+11] = 227
            luma[row+2:row+9, col+2:col+9] = 21
            luma[row+4:row+7, col+4:col+7] = 210
        cb = 90+luma[::2, ::2]//4
        cr = 148-luma[::2, ::2]//6
        frames.append(np.concatenate([p.ravel() for p in (luma, cb, cr)]))
    assert len(set(map(bytes, frames))) == len(frames)
    return np.asarray(frames, dtype=np.uint8)


def fresh():
    original, other = sequence(734021), sequence(251639)[::-1].copy()
    assert set(map(bytes, original)).isdisjoint(map(bytes, other))
    base = list(range(len(original)))
    rng = np.random.default_rng(761910)
    pcm = rng.integers(-9000, 9000, (len(base), 1600))
    # (source start, length, position of the inserted occurrence in B)
    copies = {'adjacent': (37, 13, 50), 'spaced': (28, 11, 72),
              'six': (41, 6, 68), 'five': (41, 5, 68), 'seventy': (19, 10, 89)}
    for name in NAMES:
        left, x = original.copy(), pcm.copy()
        ids, path, events = base, base, []
        if name in copies:
            start, length, where = copies[name]
            ids = base[:where]+base[start:start+length]+base[where:]
            path = base[:where]+[None]*length+base[where:]
            events = [where+length]
        elif name in ('twins', 'lookalike'):
            left[69:81] = left[27:39]
            x[69:81] = x[27:39]
            if name == 'lookalike':
                # The second take shares the trajectory and soundtrack but
                # changes the target's center in both encodes.
                for k in range(69, 81):
                    row, col = target(k-42)
                    y = left[k, :256*144].reshape(144, 256)
                    y[row+4:row+7, col+4:col+7] = 117
                assert len(set(map(bytes, left))) == len(base)
            events = [81]
        elif name == 'unequal':
            ids = path = base[:25]+base[32:77]+base[81:]
            events = [25, 70]
        if name == 'unrelated':
            path = [None]*len(base)
            right, y = other, rng.integers(-9000, 9000, x.shape)
        else:
            right, y = left[ids], x[ids]
        for q in RATES:
            yield name, q, left, right, path, x, y, set(), events, 23
