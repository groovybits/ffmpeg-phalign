"""Two synthetic scenes for independent source-index and weak-blend tests.

render(name) returns a uint8 array with one flat, limited-range YUV420P
picture per row. Running this file verifies source labels only.
"""

import numpy as np

W, H, COUNT = 256, 144, 80
SCENES = ("courtyard", "glider")
_SPANS = ((11, 25, 1), (33, 34, -1), (46, 69, -1))


def _sample(image, x, y):
    """Bilinear sampling within the padded source plane."""
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    if i.min() < 0 or j.min() < 0 or i.max()+1 >= image.shape[1] or j.max()+1 >= image.shape[0]:
        raise ValueError("Sample falls outside the source")
    u, v = x-i, y-j
    top = (1-u)*image[j, i] + u*image[j, i+1]
    bottom = (1-u)*image[j+1, i] + u*image[j+1, i+1]
    return (1-v)*top + v*bottom


def _stone():
    """Build an irregular paving surface once, with texture fixed in world space."""
    rng = np.random.default_rng(381927)
    y, x = np.indices((224, 448), dtype=float)
    grain = np.zeros_like(x)
    for pitch, amplitude in ((1, 5), (3, 7), (11, 9), (37, 15)):
        field = rng.normal(size=(224//pitch+2, 448//pitch+2))
        grain += amplitude*_sample(field, x/pitch, y/pitch)
    joints = np.arange(0, 261, 26) + rng.uniform(-3, 3, 11)
    joints[0] = -5
    rows = np.searchsorted(joints, y, side="right")-1
    dy = np.minimum(y-joints[rows], joints[rows+1]-y)
    steps = rng.uniform(36, 62, (len(joints), 16)).cumsum(axis=1)
    steps -= rng.uniform(67, 82, (len(joints), 1))
    cols = (x[..., None] > steps[rows]).sum(axis=2)-1
    dx = np.minimum(x-steps[rows, cols], steps[rows, cols+1]-x)
    tone = rng.uniform(-19, 19, steps.shape)[rows, cols]
    edge = np.minimum(dx, dy) + grain*.025
    shade = np.clip((x*.49+y-148)/18, 0, 1)
    y_plane = 113 + tone + grain + 33*shade - 62*np.clip(1.8-edge, 0, 1)
    return y_plane, 119 - .20*tone + .06*grain, 137 + .27*tone - .1*grain


def _courtyard(x, y):
    planes = _stone()
    for i in range(COUNT):
        # Slow footsteps superimpose roll, vertical bob and fore-aft sway.
        phase = 2*np.pi*i/17.3
        yaw = .024*np.sin(phase*.5) + .008*np.sin(phase*1.4)
        scale = 1 + .018*np.cos(phase)
        u = scale*(np.cos(yaw)*x - np.sin(yaw)*y)
        v = scale*(np.sin(yaw)*x + np.cos(yaw)*y)
        u += 153 + 1.66*i + 1.9*np.sin(phase*.5)
        v += 102 + .24*i + 2.5*np.cos(phase) + .55*np.sin(phase*2.1)
        yield tuple(_sample(plane, u, v) for plane in planes)


def _glider(x, y):
    # A stationary, shaded leaf with branching veins.
    r = y - .24*x + .0009*x*x
    midrib = np.exp(-(r/2.5)**2)
    branches = np.maximum(0, np.cos(.21*x - .38*np.abs(r) + .002*r*r))**14
    surface = 94 + 28*np.exp(-((x+41)**2 + (y+20)**2)/5600)
    surface += 4*np.sin(.41*x+.27*y) + 19*midrib + 11*branches
    for i in range(COUNT):
        # A small winged insect banks along an arc above the leaf.
        u = x - (-87 + 2.14*i + 2.7*np.sin(.13*i))
        v = y - (20*np.cos(.076*i) + 8*np.sin(.20*i))
        angle = np.arctan2(-1.52*np.sin(.076*i)+1.6*np.cos(.20*i),
                           2.14+.351*np.cos(.13*i))
        along = np.cos(angle)*u + np.sin(angle)*v
        across = np.cos(angle)*v - np.sin(angle)*u
        span = 4.6 + 2.4*np.cos(1.21*i)
        wing = ((along + .28*np.abs(across))/3.3)**2 + ((np.abs(across)-span)/span)**2
        wings = np.clip(3.5*(1.08-wing), 0, 1)
        body = np.clip(2.5*(1-(along/6.3)**2-(across/1.38)**2), 0, 1)
        shadow = np.exp(-((u-4)**2/65 + (v-5)**2/49))
        luma = (surface - 18*shadow)*(1-wings) + 208*wings
        yield luma*(1-body) + 32*body, 102 + 20*wings + 6*midrib, 91 + 69*wings + 16*body


def render(name):
    """Return 80 flattened pictures with a 256 by 144 luma plane."""
    y, x = np.indices((H, W), dtype=float)
    scene = dict(zip(SCENES, (_courtyard, _glider)))[name]
    frames = []
    for lum, cb, cr in scene(x-W/2, y-H/2):
        planes = [lum.round().clip(16, 235).ravel()]
        for color in (cb, cr):
            reduced = color.reshape(H//2, 2, W//2, 2).mean(axis=(1, 3))
            planes.append(reduced.round().clip(16, 240).ravel())
        frames.append(np.concatenate(planes).astype(np.uint8))
    return np.stack(frames)


def verify():
    for name in SCENES:
        src = render(name)
        originals = {row.tobytes() for row in src}
        if (src.dtype != np.uint8 or src.shape != (COUNT, W*H*3//2)
                or len(originals) != COUNT):
            raise ValueError("Invalid source geometry or repeated picture")
        for weight in (0, 5, 10, 15, 25):
            changed = set()
            other = src.copy()
            for lo, hi, sign in _SPANS:
                rows = np.arange(lo, hi)
                mix = src[rows].astype(np.int32)*(100-weight)
                mix += src[rows+sign].astype(np.int32)*weight
                other[rows] = (mix+50)//100
                if weight:
                    changed.update(range(lo, hi))
            actual = set(np.flatnonzero(np.any(other != src, axis=1)))
            if actual != changed or any(other[j].tobytes() in originals for j in changed):
                raise ValueError("A mixture has an invalid source label")


if __name__ == "__main__":
    verify()
    print("Raw source and mixture labels verified.")
