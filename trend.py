"""Require three adjacent phase estimates with evidence at the center."""
import numpy as np


def trios(a, b, selected):
    def agreement(x, y):
        x, y = x-x.mean(), y-y.mean()
        return 2*x.dot(y)/(x.dot(x)+y.dot(y)+1)

    def check(i, j):
        left = a[i-3:i+4].reshape(7, -1).astype(np.float64)
        right = b[j-3:j+4].reshape(7, -1).astype(np.float64)
        u, v = np.diff(left, axis=0), np.diff(right, axis=0)
        delta = [agreement(p, q) for p, q in zip(u, v)]
        bend = agreement(u[2]-u[3], v[2]-v[3])
        return min(delta[2:4]) >= .20 and np.median(delta) >= .50 and bend >= .20

    pool = {(i, j) for i, j in selected if check(i, j)}
    return {(i, j) for i, j in pool
            if any(all((i+t, j+t) in pool for t in range(d, d+3)) for d in (-2, -1, 0))}
