"""Original edit fixtures. Only NumPy is needed to generate or check the arrays."""

import numpy as np

W, H, COUNT = 256, 144, 80
SCENES = ("marble", "arcade")
SPANS = ((11, 25, 1), (33, 34, -1), (46, 69, -1))


def _marble(x, y):
    """A marble passes slowly over the crest of a narrow track."""
    # The motion nearly stops at the crest, but no exposure is duplicated.
    def height(u):
        return 95 - 28*np.exp(-((u-128)/44)**2)

    depth = y-height(x)
    table = 116 + 12*np.sin(x/49) + 8*np.cos(y/15) + 3*np.cos((x+y)/3)
    lip = np.clip(1.5-np.abs(depth), 0, 1)
    channel = np.clip(6-np.abs(depth-3), 0, 1)
    tabletop = table - 43*channel + 91*lip
    cb0 = 115 + 5*np.cos(x/33) + 17*channel
    cr0 = 142 - 12*channel + 4*np.sin(y/18)
    t = np.arange(COUNT-1)
    speed = .26 + 3.32*(1-np.exp(-((t-39)/14)**4))
    travel = np.r_[0., np.cumsum(speed)]
    for distance in travel:
        cx = 128 + distance - travel[-1]/2
        cy = height(cx)-7.5
        u, v = x-cx, y-cy
        radius = np.hypot(u, v)
        coverage = np.clip(7.8-radius, 0, 1)
        z = np.sqrt(np.maximum(0, 1-(radius/7.5)**2))
        # The colored vein rotates with the sphere, the reflection stays above it.
        phase = distance/7.5
        vein = np.exp(-((u*np.cos(phase)+v*np.sin(phase)+2*z)/1.05)**2)
        shine = np.exp(-((u+2.7)**2+(v+3.8)**2)/1.4)
        value = 31 + 64*z - 3*v + 57*vein + 118*shine
        shadow = np.exp(-((u-3)/8)**2-((v-7)/2.1)**2)
        lum = (tabletop-37*shadow)*(1-coverage) + value*coverage
        cb = cb0*(1-coverage) + (179-51*vein)*coverage
        cr = cr0*(1-coverage) + (99+42*vein)*coverage
        yield lum, cb, cr


def _arcade(x, y):
    """An oblique tracking shot along a row of arches in late sunlight."""
    rng = np.random.default_rng(354811)
    stone = rng.uniform(-8, 8, size=(24, 40))
    shutters = rng.uniform(0, 1, size=24)
    for t in range(COUNT):
        # All architectural features move together on one projected plane.
        depth = 1 + .00093*(x-128) + .025*np.sin(t*.054)
        u = (x-128)/depth + 182 + 3.07*t + 2.8*np.sin(t*.067)
        v = (y-72)/depth + 86 + 3.6*np.sin(t*.096)
        bay = (u//57).astype(int)
        dx = u % 57 - 28.5
        dy = np.minimum(v-63, 0)
        arch = np.hypot(dx, dy)
        opening = np.clip(21.7-arch, 0, 1)*np.clip(131-v, 0, 1)
        block = ((u+12*((v//10) % 2))//24).astype(int)
        row = (v//10).astype(int)
        wall = 174 + stone[row, block] - 32*np.clip(1-v % 10, 0, 1)
        wall -= 22*(((u+12*(row % 2)) % 24) < 1)
        wall += 31*np.exp(-((arch-24)/1.5)**2)
        wall -= 26*np.exp(-((v-31)/1.6)**2)
        # Open shutters create irregular patches of reflected light.
        inside = 42 + 53*shutters[bay] + 8*np.sin(v*.65)
        panes = (np.abs(dx) < 14) & (v > 56) & (v < 112)
        bars = (np.abs(dx) < 1.5) | (np.abs(v-84) < 1.3)
        inside += panes*(1-bars)*(45+24*np.sin(.09*v+bay))
        inside += 21*np.tanh((dx+5*shutters[bay])/2)
        sun = np.clip((v-.29*u+32)/8, 0, 1)
        lum = wall*(1-opening) + inside*opening - 18*sun
        cb = 106 + 39*opening + 7*sun
        cr = 143 - (19+16*shutters[bay])*opening - 4*sun
        yield lum, cb, cr


def render(name):
    """Return 80 flattened, limited-range YUV420P frames at 256 by 144."""
    make = {"marble": _marble, "arcade": _arcade}[name]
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
    """Verify source uniqueness, index edits and rounded mixture labels."""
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
