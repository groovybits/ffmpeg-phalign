"""Test whether nearby existing pairs corroborate a proposed offset."""


def bracketed(fixed, added):
    """Require same-offset pairs on each side within three positions."""
    lhs = dict(fixed)
    rhs = {j: i for i, j in fixed}

    def supported(i, j):
        for d in (-3, -2, -1, 1, 2, 3):
            if lhs.get(i+d, j+d) != j+d or rhs.get(j+d, i+d) != i+d:
                return False
        return all(any((i+t*d, j+t*d) in fixed for t in (1, 2, 3)) for d in (-1, 1))

    return {(i, j) for i, j in added if supported(i, j)}
