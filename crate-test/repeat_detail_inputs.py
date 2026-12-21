# SPDX-License-Identifier: LGPL-2.1-or-later
"""Distinguish matching small details from an edit on only one delivery."""
import numpy as np

NAMES = ('clean', 'twins', 'strong', 'weak', 'edit_b', 'insert')
RATES = (25, 35)
START, COPY, LENGTH = 23, 58, 12


def point(t):
    return 67+round(29*np.sin(t/9)), 21+2*t


def source():
    row, col = np.indices((144, 256))
    field = 62+((col+2*row)//12 % 5)*20+((row-col)//9 % 3)*6
    frames = []
    for t in range(96):
        y = field.copy()
        if t < 10 or t >= 86:
            y = np.roll(y, (3*t, 4*t), axis=(0, 1))
            y[20+t:36+t, 48:198] = 217
        else:
            r, c = point(t)
            y[r-6:r+7, c-2:c+3] = 232
            y[r-2:r+3, c-6:c+7] = 232
            y[r-1:r+2, c-1:c+2] = 40
        u = 152-y[::2, ::2]//4
        v = 87+y[::2, ::2]//3
        frames.append(np.concatenate([p.ravel() for p in (y, u, v)]))
    return np.array(frames, dtype=np.uint8)


def detail(frames, strength):
    for k in range(LENGTH):
        r, c = point(START+k)
        y = frames[COPY+k, :256*144].reshape(144, 256)
        patch = y[r-1:r+2, c-1:c+2]
        assert np.all(patch == 40)
        patch += strength


def fresh():
    original = source()
    assert len(set(map(bytes, original))) == len(original)
    ids = list(range(len(original)))
    pcm = np.random.default_rng(573018).integers(-9800, 9800, (len(ids), 1600))
    first = slice(START, START+LENGTH)
    second = slice(COPY, COPY+LENGTH)
    for name in NAMES:
        left, x = original.copy(), pcm.copy()
        edited = set()
        path = ids
        events = [] if name == 'clean' else [COPY+LENGTH]
        if name == 'insert':
            order = ids[:COPY]+ids[first]+ids[COPY:]
            path = ids[:COPY]+[None]*LENGTH+ids[COPY:]
            right, y = left[order], x[order]
        else:
            if name != 'clean':
                left[second] = left[first]
                x[second] = x[first]
            if name in ('strong', 'weak'):
                detail(left, 164 if name == 'strong' else 16)
                assert len(set(map(bytes, left))) == len(ids)
            right, y = left.copy(), x.copy()
            if name == 'edit_b':
                # Same B as strong, but A still contains a true repeat.
                detail(right, 164)
                edited = set(ids[second])
        for q in RATES:
            yield name, q, left, right, path, x, y, edited, events, 19
