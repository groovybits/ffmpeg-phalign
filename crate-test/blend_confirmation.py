# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated 30 fps comparisons with a rising diamond and two edit intervals."""
import numpy as np

NAMES = ('clean', 'prev5', 'next5', 'blend25', 'dissolve', 'luma_mark', 'chroma_mark')
RATES = (28, 35)
BLOCKS = (range(22, 34), range(60, 72))
POSITIONS = tuple(j for block in BLOCKS for j in block)
Y_SIZE = 256*144


def source():
    rng = np.random.default_rng(772403)
    row, col = np.indices((144, 256))
    tiles = rng.integers(52, 144, (18, 32))
    field = tiles[row//8, ((col+row//2)//8) % 32] + (row+5*col) % 13
    frames = []
    for t in range(110):
        y = field.copy()
        if 10 <= t < 100:
            # A bright diamond with a narrow dark border and two inner notches.
            # The vertical movement is monotonic even at horizontal reversals.
            r, c = 120-t, 53+5*abs((t+3) % 56-28)
            for dy in range(-6, 7):
                radius = 6-abs(dy)
                y[r+dy, c-radius:c+radius+1] = 24
                if radius:
                    y[r+dy, c-radius+1:c+radius] = 229
            y[r-2:r+3, c-2:c+3:4] = 38
        else:
            y = np.roll(y, (-4*t, t), axis=(0, 1))
            y[5+t:22+t, 57:139] = 219
        cb = 82+y[::2, ::2]//3
        cr = 150-y[::2, ::2]//6
        frames.append(np.concatenate([p.ravel() for p in (y, cb, cr)]))
    return np.array(frames, dtype=np.uint8)


def blend_spec(label, j):
    """Return (source index offset, percentage) or None for an unmixed position."""
    if j not in POSITIONS:
        return None
    if label in ('prev5', 'next5'):
        return (-1 if label == 'prev5' else 1), 5
    if label == 'blend25':
        return (1 if j in BLOCKS[0] else -1), 25
    if label == 'dissolve':
        # Each ramp points ten pictures back within the same continuous segment.
        return -10, 8*(1+next(block.index(j) for block in BLOCKS if j in block))
    return None


def fresh():
    left = source()
    assert len(set(map(bytes, left))) == len(left)
    # A48 through A54 are absent from both delivery tracks.
    path = list(range(48))+list(range(55, len(left)))
    x = np.random.default_rng(841229).integers(-10200, 10200, (len(left), 1600))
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
                elif label in ('luma_mark', 'chroma_mark'):
                    # The two marks cover the same moving area below the diamond.
                    col = 104-j
                    if label == 'chroma_mark':
                        cr = right[j, Y_SIZE+128*72:].reshape(72, 128)
                        patch = cr[62:65, col:col+3]
                        assert patch.min() >= 96
                        patch -= 80
                        assert np.array_equal(right[j, :Y_SIZE+128*72], left[i, :Y_SIZE+128*72])
                    else:
                        luma = right[j, :Y_SIZE].reshape(144, 256)
                        patch = luma[124:130, 2*col:2*col+6]
                        assert patch.max() <= 163
                        patch += 72
                        assert np.array_equal(right[j, Y_SIZE:], left[i, Y_SIZE:])
                else:
                    continue
                edited.add(j)
            assert edited == (set() if label == 'clean' else set(POSITIONS))
            assert edited == {j for j, i in enumerate(path) if not np.array_equal(left[i], right[j])}
            assert len(set(map(bytes, right))) == len(right)
            assert len(set(map(bytes, left)) & set(map(bytes, right))) == len(path)-len(edited)
            yield label, crf, left, right, path, x, y, edited, [48], 29
