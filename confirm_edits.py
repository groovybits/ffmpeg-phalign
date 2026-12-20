"""Independent motion arrays and raw source checks for edit comparisons."""

import numpy as np

W, H, COUNT = 256, 144, 80
SCENES = ("gust", "spindle")
SPANS = ((11, 25, 1), (33, 34, -1), (46, 69, -1))


def _gust(x, y):
    """Several layers of tumbling leaves overlap on a windy day."""
    rng = np.random.default_rng(315807)
    leaves = rng.uniform(size=(43, 8))
    for t in range(COUNT):
        # A distant, slowly moving fence. Each depth layer has its own drift.
        s = x + 1.42*t
        gap = np.clip(2.4-np.abs(s % 24 - 12), 0, 1)
        lum = 97 + 13*np.sin(.08*s+.03*y) + 6*np.sin(.77*s+.07*y) - 35*gap
        cb = 136 + 5*np.cos(.11*s)
        cr = 121 + 8*np.sin(.048*y)
        for k, (ox, oy, speed, size, spin, shade, phase, lean) in enumerate(leaves):
            layer = k/len(leaves)
            scale = 8 + 12*layer + 6*size
            drift = (3.1 + 5.4*layer + 1.7*speed)*t
            angle = 6.28*phase + (.14+.21*spin)*t
            cx = (ox*(W+64)+drift+9*np.cos(angle)) % (W+64) - 32
            cy = (oy*(H+64)+(1.1+2.9*lean)*t+13*np.sin(.57*angle)) % (H+64) - 32
            # Limit rasterization to the visible portion of the leaf.
            box = np.s_[max(0, int(cy)-28):max(0, int(cy)+29),
                        max(0, int(cx)-28):max(0, int(cx)+29)]
            u, v = x[box]-cx, y[box]-cy
            roll = .5 + .5*np.cos(.72*angle + k)
            across = scale*(.18+.41*roll)
            a = (u*np.cos(angle) + v*np.sin(angle))/scale
            b = (v*np.cos(angle) - u*np.sin(angle))/across
            veins = np.maximum(0, np.cos(27*a - 6*np.abs(b)))**6
            edge = 1 - a*a - np.abs(b) + .045*veins
            alpha = np.clip(across*edge+.5, 0, 1)
            value = 74 + 91*shade + 31*roll + 17*veins - 22*b
            value += 23*np.exp(-80*b*b)
            for plane, ink in ((lum, value), (cb, 82+21*lean), (cr, 102+76*shade)):
                plane[box] += alpha*(ink-plane[box])
        yield lum, cb, cr


def _spindle(x, y):
    """A turning thread spool moves between direct light and soft shadow."""
    # A stationary cast-metal housing surrounds a small exposed cylinder.
    u, v = x-161.5, y-73.5
    housing = 124 + 11*np.sin(y/15) + 3*np.cos(2*x+.04*y)
    housing += 25*np.tanh((x-59)/2) - 16*np.tanh((x-215)/2)
    recess = np.maximum(np.abs(u)-32, np.abs(v)-24)
    housing -= 59*np.clip(1-recess, 0, 1)
    housing += 27*np.exp(-((recess-2)/1.1)**2)
    for px, py in ((83, 30), (83, 113), (220, 30), (220, 113)):
        r = np.hypot(x-px, y-py)
        housing += 33*np.exp(-((r-5)/1.3)**2) - 54*(r < 3)
    for t in range(COUNT):
        phase = .141*t + .71*np.sin(.097*t)
        level = .23 + .77*(.5+.5*np.cos(.123*t+.8))
        # Map the thread pattern onto a cylindrical surface. The winding
        # slowly traverses the shaft while rotating through the light.
        h = v - 1.4*np.sin(phase)
        angle = np.arcsin(np.clip(h/14, -1, 1))
        a = angle + phase
        axis = u + 2*np.sin(.123*t)
        coil = 1.37*axis + 4.8*a + .9*np.sin(.39*axis-a)
        yarn = np.sin(coil) + .56*np.cos(1.97*coil + a)
        stripe = np.tanh(4*np.sin(.22*axis + 1.2*a))
        shine = np.exp(-((angle+.48)/.19)**2)
        body = np.clip(14.5-np.abs(h), 0, 1)*np.clip(24.5-np.abs(axis), 0, 1)
        rim = np.clip(2.5-np.abs(np.abs(axis)-25), 0, 1)*np.clip(19-np.abs(h), 0, 1)
        thread = 90 + level*(48 + 33*yarn + 21*stripe + 36*shine)
        metal = 73 + 57*level + 48*np.cos(.21*h + phase)
        lum = housing + body*(thread-housing)
        lum += rim*(metal-lum)
        cb = 132 + 4*np.sin(y/24) - body*level*(29+14*stripe)
        cr = 122 + 6*np.cos(x/17) + body*level*(41-16*stripe)
        yield lum, cb, cr


def render(name):
    """Return 80 flattened uint8 pictures at 256 by 144 in limited YUV420P."""
    make = {"gust": _gust, "spindle": _spindle}[name]
    y, x = np.indices((H, W), dtype=np.float64)
    frames = []
    for lum, cb, cr in make(x, y):
        planes = [np.rint(lum).clip(16, 235).ravel()]
        for channel in (cb, cr):
            sub = channel.reshape(H//2, 2, W//2, 2).mean(axis=(1, 3))
            planes.append(np.rint(sub).clip(16, 240).ravel())
        frames.append(np.concatenate(planes).astype(np.uint8))
    return np.stack(frames)


def verify():
    """Check unique source labels, frame ordering and mixture rounding."""
    for name in SCENES:
        src = render(name)
        indices = {frame.tobytes(): i for i, frame in enumerate(src)}
        if src.dtype != np.uint8 or src.shape != (COUNT, W*H*3//2) or len(indices) != COUNT:
            raise ValueError(f"Invalid source for {name}")
        ids = list(range(COUNT))
        for order in (ids[::2], ids[1::2], ids[:33]+ids[34:48]+[47]+ids[48:]):
            if [indices[frame.tobytes()] for frame in src[order]] != order:
                raise ValueError(f"Unexpected frame order for {name}")
        for weight in (0, 5, 10, 15, 25):
            expected = set()
            target = src.copy()
            for lo, hi, step in SPANS:
                idx = np.arange(lo, hi)
                mix = src[idx].astype(np.int32)*(100-weight)
                mix += src[idx+step].astype(np.int32)*weight
                target[idx] = (mix+50)//100
                if weight:
                    expected.update(range(lo, hi))
            actual = set(np.flatnonzero(np.any(src != target, axis=1)))
            if actual != expected or any(target[i].tobytes() in indices for i in actual):
                raise ValueError(f"Incorrect mixture labels for {name} at {weight}%")
            if len({frame.tobytes() for frame in target}) != COUNT:
                raise ValueError(f"Repeated output for {name} at {weight}%")


if __name__ == "__main__":
    verify()
    print("Raw labels verified.")
