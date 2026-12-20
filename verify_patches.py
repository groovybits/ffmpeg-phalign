"""Independent synthetic motion fixtures with raw source-label checks.

Each output row holds one limited-range YUV420P picture. No external
assets or video software are required.
"""

import numpy as np

W, H, COUNT = 256, 144, 80
SCENES = ("snowlight", "circuit")
SPANS = ((11, 25, 1), (33, 34, -1), (46, 69, -1))


def _snowlight(x, y):
    """Drifting flecks inside a small frosted window in a fixed wooden frame."""
    u, v = x-147, y-68
    # Confine every moving sample to the same part of the frame.
    pane = (np.abs(u) < 36) & (np.abs(v) < 25)
    trim = (np.abs(u) < 41) & (np.abs(v) < 30)
    grain = np.sin(y*.65 + 1.6*np.cos(x/24) + .004*x)
    wood = 89 + 13*grain + 4*np.sin(2.08*y+.026*x) + 15*np.cos(x/37)
    wood -= 35*(y % 45 < 2)
    frame = np.where(trim, 50+8*grain, wood)
    backdrop = 119 + .61*v + 8*np.cos(.23*u) - 6*np.sin(.38*v+.21*u)
    backdrop -= 14*np.exp(-((u+14)/6)**2)
    static = np.where(pane, backdrop, frame)
    cool = np.where(pane, 149+.14*u, 111+2*grain)
    warm = np.where(pane, 119-.12*v, 145+4*grain)
    rng = np.random.default_rng(810939)
    points = rng.uniform([0, 0, .35, .35], [76, 54, 1.25, 1.7], (41, 4))
    px, py = u[pane], v[pane]
    for t in range(COUNT):
        layer = np.zeros_like(px)
        for k, (ox, oy, speed, size) in enumerate(points):
            cx = (ox + .19*t + 2.8*np.sin(.087*t+k)) % 76 - 38
            cy = (oy + speed*t + .6*np.cos(.22*t + k*.56)) % 54 - 27
            radius = ((px-cx)**2 + (py-cy)**2) / size**2
            layer += (27 + 9*(k % 4))*np.maximum(0., 1 - radius/2)**2
        lum, cb, cr = static.copy(), cool.copy(), warm.copy()
        lum[pane] += layer
        cb[pane] -= .14*layer
        cr[pane] += .08*layer
        yield lum, cb, cr


def _circuit(x, y):
    """A dense etched board slides and tilts beneath a fixed inspection lamp."""
    rng = np.random.default_rng(284037)
    parts = rng.integers(0, 256, size=(32, 40), dtype=np.int32)
    texture = rng.normal(0, 6, size=(384, 640))
    lamp = 34*np.exp(-((x-158)/53)**2 - ((y-61)/80)**2)
    for t in range(COUNT):
        angle = -.16+.23*np.sin(.041*t)
        ca, sa = np.cos(angle), np.sin(angle)
        # Perspective varies the apparent pitch of narrow conductors.
        scale = 1.04 + .0012*(y-72) + .045*np.cos(.13*t)
        u = (ca*(x-128) + sa*(y-72))*scale + 171 + 3.26*t
        v = (-sa*(x-128) + ca*(y-72))*scale + 162 + 41*np.sin(.068*t)
        if u.min() < 0 or u.max() >= 640 or v.min() < 0 or v.max() >= 384:
            raise ValueError("Board texture is too small")
        a, b = u % 16, v % 12
        tile = parts[(v//12).astype(int), (u//16).astype(int)]
        tracks = np.cos(2.17*v + .5*np.sin(u*.76)) > .05
        lands = (a-2.8)**2 + (b-5.8)**2 < 3.8
        holes = (a-2.8)**2 + (b-5.8)**2 < .8
        package = (tile % 4 != 0) & (a > 5) & (a < 14) & (b > 2.6) & (b < 9.4)
        pins = (a > 5) & (a < 14) & (a % 2.3 < 1.1) & (np.abs(b-6) < 5.5)
        mark = package & (a < 7.4) & (b < 5.5)
        copper = (tracks & (a < 5)) | lands | pins
        lum = np.where(copper, 157., 73.) + (tile % 21) - 10
        lum = np.where(package, 32.+tile % 32, lum)
        lum = np.where(mark, 192., np.where(holes, 21., lum))
        lum += texture[v.astype(int), u.astype(int)] + lamp
        cb = np.where(package, 130., np.where(copper, 87., 115.))
        cr = np.where(package, 126., np.where(copper, 161., 98.))
        yield lum, cb, cr


def render(name):
    """Return 80 flattened uint8 pictures with 256 by 144 luma samples."""
    make = {"snowlight": _snowlight, "circuit": _circuit}[name]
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
    """Check source uniqueness and all four nonzero mixture strengths."""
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
