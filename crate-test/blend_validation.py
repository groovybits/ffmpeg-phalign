# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paired variants of the striped scene with changed palette, orientation and GOP."""
import numpy as np

from blend_last import fresh as striped


def transform(frames):
    out = []
    for start, w, h in ((0, 256, 144), (36864, 128, 72), (46080, 128, 72)):
        part = frames[:, start:start+w*h].reshape(-1, h, w)
        out.append(np.flip(part, axis=(1, 2)).reshape(len(part), -1))
    y, cb, cr = out
    return np.concatenate([y, cr, cb], axis=1)


def fresh():
    for name, q, a, b, path, x, y, edited, events, _ in striped():
        yield name, q+2, transform(a), transform(b), path, x, y, edited, events, 19
