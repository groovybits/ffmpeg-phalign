# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated replay controls. A None in the authored path represents an insertion."""
import numpy as np

NAMES = ('clean', 'twins', 'omit_first', 'omit_second', 'adjacent', 'spaced', 'six',
         'five', 'edge64', 'beyond65', 'lookalike', 'unequal', 'unrelated', 'pan')


def meter():
    from test_replays import moving
    frames = moving(195803, 108)
    for k in range(12, 96):
        frames[k] = frames[11]
        y = frames[k, :256*144].reshape(144, 256)
        x, r = 219-2*(k-12), 65+round(24*np.sin(k/7))
        y[r:r+4, x:x+9] = 228
        y[r+4:r+9, x+1:x+5] = 23
        y[r+6:r+9, x+5:x+8] = 194
    assert len(set(map(bytes, frames))) == len(frames)
    return frames


def fresh():
    from test_replays import moving
    original = meter()
    base = list(range(len(original)))
    rng = np.random.default_rng(529681)
    noise = rng.integers(-10500, 10500, (len(original), 1600))
    other = moving(993540, len(original))
    assert set(map(bytes, other)).isdisjoint(map(bytes, original))
    for name in NAMES:
        src = (other if name == 'pan' else original).copy()
        x = noise.copy()
        path, ids, events = base, base, []
        if name in ('twins', 'omit_first', 'omit_second', 'lookalike'):
            src[50:64] = src[36:50]
            x[50:64] = x[36:50]
            events = [64]
            if name == 'lookalike':
                # Another take follows the same path with a different foreground.
                for k in range(50, 64):
                    y = src[k, :256*144].reshape(144, 256)
                    y[42:49, k+30:k+37] = 225
                assert len(set(map(bytes, src))) == len(src)
            elif name.startswith('omit'):
                cut = 36 if name == 'omit_first' else 50
                path = ids = base[:cut]+base[cut+14:]
                events = [50]
        elif name == 'unequal':
            path = ids = base[:27]+base[32:70]+base[79:]
            events = [27, 65]
        elif name == 'unrelated':
            path = [None]*len(base)
        elif name != 'clean':
            start, length, where = {
                'adjacent': (36, 14, 50), 'spaced': (31, 12, 67),
                'six': (32, 6, 54), 'five': (32, 5, 54),
                'edge64': (21, 10, 85), 'beyond65': (21, 10, 86),
                'pan': (34, 12, 69),
            }[name]
            ids = base[:where]+base[start:start+length]+base[where:]
            path = base[:where]+[None]*length+base[where:]
            events = [where+length]
        right = other if name == 'unrelated' else src[ids]
        y = rng.integers(-10500, 10500, x.shape) if name == 'unrelated' else x[ids]
        for q in (27, 38):
            yield name, q, src, right, path, x, y, set(), events, 21
