"""Two procedural fixtures with motion confined to small image regions.

render(name) returns one row per frame in planar, limited-range YUV420P.
Run this file directly to verify the raw source and blend labels.
"""

import numpy as np


W, H, COUNT = 256, 144, 80
SCENES = ("shoal", "plotter")
SPANS = ((11, 25, 1), (33, 34, -1), (46, 69, -1))


def _shoal(x, y):
    """A small fish passes behind a translucent plate with opaque markings."""
    light = np.sin(x/18+y/11) + .55*np.cos(y/6-x/31)
    floor = np.clip((y-114+6*np.sin(x/21))/3, 0, 1)
    sand = np.cos(x*1.13+y*.46) + np.sin(x*.60-y*1.54)
    background = 110 - .31*y + 7*light + floor*(45+11*sand)
    blue = 158 - 31*floor + 4*light
    red = 101 + 33*floor

    # Composite after all subject motion. The same overlay covers every frame.
    plate = (x >= 95) & (x < 162) & (y >= 47) & (y < 79)
    rim = plate & ((x == 95) | (x == 161) | (y == 47) | (y == 78))
    marks = plate & ((x-98) % 7 < 2) & (y < 54 + 5*((x-98) % 21 < 2))
    cross = ((np.abs(x-129) <= 1) & (np.abs(y-66) <= 7)
             | (np.abs(y-66) <= 1) & (np.abs(x-129) <= 7))
    opaque = rim | marks | cross
    alpha = np.where(opaque, 1., np.where(plate, .62, 0.))
    graphic = np.where(opaque, 213., 40.)

    for t in range(COUNT):
        u = x - (24 + 2.51*t + 2.8*np.sin(.12*t))
        v = y - (66 + 6*np.cos(.095*t) + .8*np.sin(.37*t))
        body = np.clip(4*(1 - (u/11)**2 - (v/5.2)**2), 0, 1)
        tail_y = v + .34*(u+9)*np.sin(.68*t)
        tail = (u < -8) & (u > -17) & (np.abs(tail_y) < .65*(-u-8))
        eye = (u-6.5)**2 + (v+1.4)**2 < 1.9
        scales = 26*np.cos(1.38*u+.45*v)
        fish = np.where(eye, 23., 172 + scales - 5*v)
        lum = background*(1-body) + body*fish + 49*tail
        cb = blue - 67*body - 24*tail
        cr = red + 78*body + 28*tail
        yield (lum*(1-alpha) + graphic*alpha,
               cb*(1-alpha) + 127*alpha,
               cr*(1-alpha) + 130*alpha)


def _plotter(x, y):
    """A contrasting drafting wheel rolls over a fixed contour drawing."""
    # All linework and printing remain fixed in image coordinates.
    field = 7*np.sin(x/34) + 4*np.cos(y/26) + 3*np.cos((x+y)/18)
    contour = np.exp(-((field - np.rint(field))/.115)**2)
    grid = (x % 24 == 0) | (y % 24 == 0)
    sheet = 206 - 69*contour - 26*grid + 2*np.sin(x*1.55+y*.91)
    tick = ((x % 6 == 0) & (y < 5 + 5*(x % 24 == 0)))
    print_row = (y >= 125) & (y < 134) & (x >= 13) & (x <= 234)
    glyph = ((x % 7 < 5) & ((7*x + 5*y + (x//7)*y) % 13 < 6))
    sheet = np.where(tick | (print_row & glyph), 64., sheet)
    radius = 9.25
    travel = 0.
    for t in range(COUNT):
        px = 29 + 2.4*t
        py = 72 + 22*np.sin(.067*t) + 4*np.cos(.153*t)
        if t:
            travel += np.hypot(px-last_x, py-last_y)
        last_x, last_y = px, py
        u, v = x-px, y-py
        r = np.hypot(u, v)
        shadow = np.clip((radius+4 - np.hypot(u-2.5, v-3))/4, 0, 1)
        cover = np.clip(radius+.5-r, 0, 1)
        phase = np.arctan2(v, u) - travel/radius
        slot = (r > 2.2) & (r < 7) & (np.cos(3*phase) > .5)
        wheel = np.where(slot | (r < 1.4), 227., 25.)
        wheel += 53*np.exp(-((r-8.4)/.43)**2)
        lum = (sheet-45*shadow)*(1-cover) + wheel*cover
        yield lum, 119 + 17*contour + 22*cover, 132 - 18*contour - 19*cover


def render(name):
    """Return 80 packed uint8 rows, each holding one 256 by 144 picture."""
    factory = {"shoal": _shoal, "plotter": _plotter}[name]
    y, x = np.indices((H, W), dtype=np.float64)
    frames = []
    for lum, cb, cr in factory(x, y):
        planes = [np.rint(lum).clip(16, 235).ravel()]
        for channel in (cb, cr):
            sub = channel.reshape(H//2, 2, W//2, 2).mean(axis=(1, 3))
            planes.append(np.rint(sub).clip(16, 240).ravel())
        frames.append(np.concatenate(planes).astype(np.uint8))
    return np.stack(frames)


def verify():
    """Reject repeated sources, unaltered blend targets and accidental copies."""
    for name in SCENES:
        src = render(name)
        originals = {frame.tobytes() for frame in src}
        if src.dtype != np.uint8 or src.shape != (COUNT, W*H*3//2) or len(originals) != COUNT:
            raise ValueError(f"Invalid source for {name}")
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
            if actual != expected or any(target[i].tobytes() in originals for i in actual):
                raise ValueError(f"Incorrect labels for {name} at {weight}%")
            if len({frame.tobytes() for frame in target}) != COUNT:
                raise ValueError(f"Repeated output for {name} at {weight}%")


if __name__ == "__main__":
    verify()
    print("Raw source and mixture labels verified.")
