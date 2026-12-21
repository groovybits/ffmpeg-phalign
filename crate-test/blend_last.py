# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated 30 fps comparisons during a camera move and a quiet interval."""
import numpy as np

NAMES = ('clean', 'next5', 'prev5', 'dissolve')
RATES = (30, 36)
BLOCKS = (range(18, 30), range(60, 72))
POSITIONS = tuple(j for block in BLOCKS for j in block)
Y_SIZE = 256*144


def source():
    rng = np.random.default_rng(984278)
    row, col = np.indices((144, 256))
    cells = rng.integers(40, 194, (12, 16))
    stripes = ((row+col)//4 % 2)*18-9
    backdrop = cells[row//12, (col//16+row//12) % 16] + stripes
    frames = []
    for t in range(106):
        # Diagonal motion stops at A38 and starts again after A91.
        step = min(t, 38)+max(0, t-91)
        y = np.roll(backdrop, (step, -3*step), axis=(0, 1))
        cb = 162-y[::2, ::2]//3
        cr = 92+y[::2, ::2]//3
        # A two-tone pennant advances one sample per picture against the set.
        c = 53+t
        y[82:96, c:c+2] = 23
        for k in range(7):
            y[82+k, c+2:c+12-k] = 230 if k < 4 else 28
        # A second object drifts in color only, counter to the pennant.
        r = 16+abs((t+5) % 24-12)
        p = 113-t
        cb[r:r+4, p:p+5] = 62
        cr[r:r+4, p:p+5] = 194
        frames.append(np.concatenate([v.ravel() for v in (y, cb, cr)]))
    return np.array(frames, dtype=np.uint8)


def blend_spec(label, j):
    """Return (source index offset, percentage) or None for an unmixed position."""
    if j not in POSITIONS:
        return None
    if label in ('prev5', 'next5'):
        return (-1 if label == 'prev5' else 1), 5
    if label == 'dissolve':
        return 8, 8*(1+next(block.index(j) for block in BLOCKS if j in block))
    return None


def fresh():
    left = source()
    assert len(set(map(bytes, left[:, :Y_SIZE]))) == len(left)
    assert 16 <= left.min() <= left.max() <= 235
    # The delivery omits A46 through A51 in both picture and sound.
    path = list(range(46))+list(range(52, len(left)))
    x = np.random.default_rng(623729).integers(-9600, 9600, (len(left), 1600))
    y = x[path]
    for crf in RATES:
        for label in NAMES:
            right = left[path]
            edited = set()
            for j in POSITIONS:
                mix = blend_spec(label, j)
                if mix is None:
                    continue
                i = path[j]
                offset, weight = mix
                assert path[j+offset] == i+offset
                a, b = left[[i, i+offset]].astype(np.int32)
                right[j] = ((100-weight)*a+weight*b+50)//100
                edited.add(j)
            assert edited == (set() if label == 'clean' else set(POSITIONS))
            assert edited == {j for j, i in enumerate(path) if not np.array_equal(left[i], right[j])}
            assert len(set(map(bytes, right))) == len(right)
            assert len(set(map(bytes, left)) & set(map(bytes, right))) == len(path)-len(edited)
            yield label, crf, left, right, path, x, y, edited, [46], 27
