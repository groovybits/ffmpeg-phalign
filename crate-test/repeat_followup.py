# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fresh detail controls with negative contrast, a different path and a shifted repeat."""
import numpy as np

NAMES = ('clean', 'twins', 'dark', 'moderate', 'edit_b', 'edit_a', 'delayed')
RATES = (26, 37)
FIRST, SECOND, LENGTH = 26, 63, 15


def source():
    from test_replays import moving
    frames = moving(571003, 112)
    points = []
    for t in range(14, 98):
        frames[t] = frames[13]
        y = frames[t, :256*144].reshape(144, 256)
        r, c = 31+abs((t*3+4) % 154-77), 225-2*t
        y[r-6:r+7, c-4:c+5] = 33
        y[r-4:r+5, c-6:c+7] = 33
        y[r-1:r+2, c-1:c+2] = 208
        if FIRST <= t < FIRST+LENGTH:
            points.append((r, c))
    assert len(set(map(bytes, frames))) == len(frames)
    return frames, points


def darken(frames, points, level):
    for k, (r, c) in enumerate(points):
        y = frames[SECOND+k, :256*144].reshape(144, 256)
        tile = y[r-1:r+2, c-1:c+2]
        assert tile.shape == (3, 3) and (tile == 208).all()
        tile -= level


def fresh():
    ref, points = source()
    ids = list(range(len(ref)))
    sound = np.random.default_rng(405117).integers(-9200, 9200, (len(ids), 1600))
    first, second = slice(FIRST, FIRST+LENGTH), slice(SECOND, SECOND+LENGTH)
    for name in NAMES:
        left, x = ref.copy(), sound.copy()
        if name != 'clean':
            left[second] = left[first]
            x[second] = x[first]
        right, y, path = left.copy(), x.copy(), ids
        edited = set()
        if name in ('dark', 'moderate', 'delayed', 'edit_a', 'edit_b'):
            level = 38 if name == 'moderate' else 148
            if name != 'edit_b':
                darken(left, points, level)
            if name != 'edit_a':
                darken(right, points, level)
            if name.startswith('edit_'):
                edited = set(ids[second])
        if name == 'delayed':
            path = ids[4:]
            right, y = right[4:], y[4:]
        events = [] if name == 'clean' else [path.index(SECOND+LENGTH)]
        for q in RATES:
            yield name, q, left, right, path, x, y, edited, events, 17
