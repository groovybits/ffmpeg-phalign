# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated YUV420p comparisons with a common cut and known blend directions."""
import numpy as np

NAMES = ('clean', 'prev3', 'next3', 'prev5', 'next5', 'blend9', 'blend25',
         'dissolve', 'pulse', 'luma_mark', 'chroma_mark')
RATES = (26, 37)
BLOCKS = (range(24, 36), range(56, 68))
POSITIONS = tuple(j for block in BLOCKS for j in block)
Y_SIZE = 256*144


def source():
    rng = np.random.default_rng(420856)
    row, col = np.indices((144, 256))
    cells = rng.integers(48, 135, (24, 32))
    field = cells[row//6, col//8]+((3*row+col) % 14)
    frames = []
    for t in range(112):
        y = field.copy()
        if t < 12 or t >= 100:
            # Faster motion in the opening and closing slates.
            y = np.roll(y, (2*t, -3*t), axis=(0, 1))
            y[24:92, 3+t:28+t] = 207
        else:
            # A left-facing pointer crosses a stationary texture in an arc.
            r, c = 45+((t-55)**2)//36, 206-2*(t-12)
            for k in range(-4, 5):
                y[r+k, c+abs(k):c+6] = 226
            y[r-1:r+2, c+3:c+10] = 22
        u = 89+y[::2, ::2]//5
        v = 155-y[::2, ::2]//4
        frames.append(np.concatenate([p.ravel() for p in (y, u, v)]))
    return np.array(frames, dtype=np.uint8)


def blend_spec(label, j):
    """Return (source index offset, percentage) or None for an unmixed position."""
    if j not in POSITIONS:
        return None
    if label in ('prev3', 'next3', 'prev5', 'next5'):
        return (-1 if label.startswith('prev') else 1), int(label[-1])
    if label in ('blend9', 'blend25'):
        return (-1 if j in BLOCKS[0] else 1), int(label[5:])
    if label == 'dissolve':
        # Two short ramps, both 300 ms ahead at 30 fps.
        return 9, 8*(1+next(block.index(j) for block in BLOCKS if j in block))
    return None


def fresh():
    left = source()
    assert len(set(map(bytes, left))) == len(left)
    # Delete A45 through A50 in picture and sound. Neither block touches the cut.
    path = list(range(45))+list(range(51, len(left)))
    x = np.random.default_rng(662317).integers(-10000, 10000, (len(left), 1600))
    y = x[path]
    for crf in RATES:
        for label in NAMES:
            right = left[path].copy()
            edited = set()
            for j in POSITIONS:
                i = path[j]
                mix = blend_spec(label, j)
                if mix is not None:
                    offset, weight = mix
                    assert path[j+offset] == i+offset
                    a, b = left[[i, i+offset]].astype(np.int32)
                    right[j] = ((100-weight)*a+weight*b+50)//100
                elif label in ('luma_mark', 'chroma_mark') or (label == 'pulse' and j == 61):
                    # The upper margin never intersects the moving pointer.
                    col = 7+j
                    if label == 'chroma_mark':
                        u = right[j, Y_SIZE:Y_SIZE+128*72].reshape(72, 128)
                        patch = u[8:11, col:col+3]
                    else:
                        z = right[j, :Y_SIZE].reshape(144, 256)
                        patch = z[16:22, 2*col:2*col+6]
                    assert patch.max() <= 155
                    patch += 80
                else:
                    continue
                edited.add(j)
            assert edited == {j for j, i in enumerate(path) if not np.array_equal(left[i], right[j])}
            assert len(set(map(bytes, right))) == len(right)
            yield label, crf, left, right, path, x, y, edited, [45], 17
