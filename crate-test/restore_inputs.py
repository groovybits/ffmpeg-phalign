# SPDX-License-Identifier: LGPL-2.1-or-later
"""Moving color chart, independent luma motion and one shared picture/sound edit."""
import numpy as np


def fresh():
    rng = np.random.default_rng(104282)
    r, c = np.indices((144, 256))
    field = rng.integers(48, 139, (18, 32))[r//8, c//8] + (r+2*c) % 12
    u, v = np.indices((72, 128))
    frames = []
    for t in range(88):
        y = field.copy()
        x = 23 + 2*t
        y[99:112, x:x+3] = 211
        y[101:105, x+3:x+9] = 26
        wheel = (u-29-(t % 9))**2 + (v-109+t)**2
        cb = np.where(wheel <= 55, 198, 95)
        cr = np.where(wheel <= 28, 49, 148)
        frames.append(np.concatenate([p.ravel() for p in (y, cb, cr)]))
    left = np.array(frames, dtype=np.uint8)
    path = list(range(39))+list(range(44, 88))
    sound = rng.integers(-10000, 10000, (88, 1600))
    edits = set(range(22, 30)) | set(range(52, 60))
    for q in (27, 37):
        for label in ('color', 'all'):
            right = left[path].copy()
            start = 256*144 if label == 'color' else 0
            for j in edits:
                i = path[j]
                offset = -1 if j < 39 else 1
                a, b = left[[i, i+offset], start:].astype(np.int32)
                right[j, start:] = (95*a+5*b+50)//100
            if label == 'color':
                assert np.array_equal(right[:, :start], left[path, :start])
            yield label, q, left, right, path, sound, sound[path], edits, [39], 23
