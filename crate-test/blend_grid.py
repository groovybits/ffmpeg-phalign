# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare motion by thirds of each picture using only the immediate neighbors."""
import numpy as np

from blend_cases import SIZE
from blend_flags import centered

Y = 256*144


def regions(buf):
    # The vertical boundaries are at x=86 and x=171.
    frames = np.frombuffer(buf, dtype=np.uint8).reshape(-1, SIZE)[:, :Y]
    frames = frames.reshape(-1, 144, 256).astype(np.int16)
    changes = np.abs(np.diff(frames, axis=0))
    sums = np.add.reduceat(changes, (0, 86, 171), axis=2)
    return sums.reshape(len(changes), 3, 48, 3).sum(axis=2)


def motion(tracks, i, j):
    # Two time steps per input, each with nine sums of absolute luma differences.
    return np.array([t[k-1:k+1] for t, k in zip(tracks, (i, j), strict=True)])


def grid(v, blocks):
    result = centered(v)
    point = result.get(('Y', 'near'))
    if point is not None:
        x, y = point
        # A strong edge moving in the same region on both inputs can
        # create a moving coding residual. Do not veto on that cue alone.
        activity = blocks.sum(axis=1)
        floor = np.median(activity, axis=(1, 2))
        local = activity[:, y*3//144, x*3//256]
        if np.all(local > floor + 1024):
            del result['Y', 'near']
    return result


def patches(buf):
    values = np.frombuffer(buf, dtype=np.uint8).reshape(-1, SIZE)[:, :Y]
    pixels = values.reshape(-1, 144, 256).astype(np.int16)
    vertical = pixels[:, 2:] + pixels[:, 1:-1] + pixels[:, :-2]
    return vertical[:, :, 2:] + vertical[:, :, 1:-1] + vertical[:, :, :-2]


def isolated(a, b, i, j):
    """Largest changing difference next to a quiet area on the other side."""
    def swing(plane, t):
        return np.maximum(abs(plane[t] - plane[t-1]), abs(plane[t] - plane[t+1]))

    d = a[i] - b[j]
    quiet, moving = swing(a, i), swing(b, j)
    y, x = np.nonzero((abs(d) >= 90) & (moving >= 54) & (quiet <= 27))
    if not 0 < len(y) <= 1400:
        return None
    dy, dx = np.ogrid[-4:5, -4:5]
    window = quiet[np.clip(y[:, None, None]+dy, 0, 141), np.clip(x[:, None, None]+dx, 0, 253)]
    valid = window.max(axis=(1, 2)) <= 36
    score = np.minimum(abs(d[y, x]), moving[y, x]) * valid
    k = score.argmax()
    if score[k] < 72:
        return None
    return int(x[k])+1, int(y[k])+1, int(np.sign(d[y[k], x[k]]))


def second_motion(a, b, i, j, primary):
    # A transition can have a second moving subject, visible on just one
    # delivery. Limit the separation to one grid cell in either dimension.
    p = isolated(a, b, i, j)
    if p is None:
        return False
    dx, dy = abs(primary[0]-p[0]), abs(primary[1]-p[1])
    if dx > 85 or dy > 48 or max(dx, dy) < 8:
        return False
    for step in (-1, 1):
        q = isolated(a, b, i+step, j+step)
        if q and q[2] == p[2] and max(abs(p[0]-q[0]), abs(p[1]-q[1])) <= 8:
            return True
    return False


class Review:
    """Reuse the grid and patch sums within one offline comparison."""

    def __init__(self, raw):
        self.raw = raw
        self.tracks = None
        self.planes = None

    def evaluate(self, v, i, j):
        result = centered(v)
        point = result.get(('Y', 'near'))
        if point is None:
            return result, result
        if self.tracks is None:
            self.tracks = tuple(map(regions, self.raw))
        guarded = grid(v, motion(self.tracks, i, j))
        if ('Y', 'near') in guarded:
            return guarded, guarded
        if self.planes is None:
            self.planes = tuple(map(patches, self.raw))
        a, b = self.planes
        if second_motion(a, b, i, j, point) or second_motion(b, a, j, i, point):
            return guarded, result
        return guarded, guarded


def color_evidence(verdict, raw, i, j):
    """Test the actual Cb or Cr motion, including on luma-stationary graphics."""
    result = verdict.copy()
    for ch in ('Cb', 'Cr'):
        point = result.get((ch, 'near'))
        if point is None:
            continue
        x, y = point
        offset = Y if ch == 'Cb' else Y + Y//4
        peaks = []
        for buf, k in zip(raw, (i, j), strict=True):
            frames = np.frombuffer(buf, dtype=np.uint8).reshape(-1, SIZE)
            plane = frames[k-1:k+2, offset:offset+Y//4].reshape(3, 72, 128)
            crop = plane[:, max(0, y-2):y+3, max(0, x-2):x+3]
            peaks.append(abs(np.diff(crop.astype(np.int16), axis=0)).max())
        if max(peaks) < 8 or min(peaks) > 4:
            del result[ch, 'near']
    return result
