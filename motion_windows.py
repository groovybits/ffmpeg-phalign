"""Propose extra centers of seven-picture windows. Diagnostic only."""
from bisect import bisect_left
from collections import Counter
import numpy as np


def changes(planes):
    raw = planes.reshape(len(planes), -1)
    ids = [row.tobytes() for row in raw]
    count = Counter(ids)
    unique = np.array([count[key] == 1 for key in ids])
    x = raw.astype(np.float32)
    delta = np.diff(x, axis=0)
    delta -= delta.mean(axis=1, keepdims=True)
    return x, delta.clip(-6, 6), unique


def proposals(a, b):
    """Both adjacent changes and the complete window must support a center."""
    if min(len(a), len(b)) < 8:
        return {}
    x, dx, ua = changes(a)
    y, dy, ub = changes(b)
    power = (dx*dx).sum(1)[:, None] + (dy*dy).sum(1)[None, :]
    sim = 2*(dx @ dy.T)/(power + 2.0)
    n, m = len(x)-6, len(y)-6
    scores = sum(sim[k:k+n, k:k+m] for k in range(6))/6
    forward, reverse = scores.argmax(1), scores.argmax(0)
    i = np.flatnonzero(reverse[forward] == np.arange(n))
    j = forward[i]
    rival = np.maximum(np.partition(scores, -2, axis=1)[i, -2],
                       np.partition(scores, -2, axis=0)[-2, j])
    votes = np.stack([sim[i+k, j+k] for k in range(6)], axis=1)
    i, j = i+3, j+3
    residual = y[j]-x[i]
    bias = ((y[j-1]-x[i-1]) + (y[j+1]-x[i+1])) * 0.5
    velocity = (x[i+1]-x[i-1]+y[j+1]-y[j-1])/4
    velocity -= velocity.mean(axis=1, keepdims=True)
    energy = np.maximum((velocity*velocity).sum(1), 1)
    raw = np.abs((velocity*residual).sum(1))/energy
    corrected = np.abs((velocity*(residual-bias)).sum(1))/energy
    keep = (ua[i] & ub[j] & (votes.mean(1) >= .55)
            & (scores[i-3, j-3]-rival >= .10)
            & (votes[:, 2:4].min(1) >= .20)
            & (raw <= .10) & (corrected <= .06)
            & (np.abs(residual).mean(1) <= 5))
    return {(int(i[k]), int(j[k])): float(raw[k]) for k in np.flatnonzero(keep)}


def phase(a, b, i, j):
    """Check the median and the energy-weighted shift across five centers."""
    x = a[i-3:i+4].reshape(7, -1).astype(np.float64)
    y = b[j-3:j+4].reshape(7, -1).astype(np.float64)
    v = (x[2:]-x[:-2]+y[2:]-y[:-2])/4
    r = y[1:-1]-x[1:-1]
    v -= v.mean(axis=1, keepdims=True)
    r -= r.mean(axis=1, keepdims=True)
    cross = (r*v).sum(1)
    energy = (v*v).sum(1)
    return max(abs(cross.sum())/max(1, energy.sum()),
               abs(np.median(cross/np.maximum(1, energy))))


def additions(a, b, fixed, excluded):
    """Preserve the screened map and any existing mixture vetoes."""
    motion = proposals(a, b)
    left = sorted(i for i, j in fixed)
    right = sorted(j for i, j in fixed)
    taken_a = {i for i, j in fixed | excluded}
    taken_b = {j for i, j in fixed | excluded}
    neighborhood = set(motion) | fixed
    candidates = {(i, j) for i, j in motion if i not in taken_a and j not in taken_b
                  and bisect_left(left, i) == bisect_left(right, j)
                  and any((i+d, j+d) in neighborhood for d in (-3, -2, -1, 1, 2, 3))}
    return {(i, j) for i, j in candidates
            if not any((i-u)*(j-v) < 0 for u, v in candidates)
            and motion[i, j] <= .06 and phase(a, b, i, j) <= .04}
