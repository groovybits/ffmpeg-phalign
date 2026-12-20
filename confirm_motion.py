"""Two independent motion fixtures with source-level blend checks.

Each row returned by render(name) contains one limited-range YUV420P frame.
The only dependency is NumPy. Running this file verifies the raw arrays.
"""

import numpy as np

W, H, COUNT = 256, 144, 80
SCENES = ("sorter", "canopy")
SPANS = ((11, 25, 1), (33, 34, -1), (46, 69, -1))


def _sorter(x, y):
    """Irregular tagged parcels move on three opposed belts under fixed rails."""
    rng = np.random.default_rng(846314)
    # Tags have stable ink, color and spacing for the duration of the shot.
    lines = rng.uniform(0, 1, (3, 48, 64))
    paint = rng.uniform(-1, 1, (3, 48, 3))
    track = (y//48).astype(int)
    across = y % 48
    speed = np.array([7.45, -10.7, 5.6])[track]
    rail = np.minimum(across, 48-across)
    for t in range(COUNT):
        s = x - speed*(t + .56*np.sin(.143*t)) + 59*track + 749
        # Slightly different belt pitches gradually change the relative positions.
        pitch = 56 + track*8
        parcel = (s//pitch).astype(int)
        u = s % pitch
        v = across - 2*paint[track, parcel, 2]
        ink = lines[track, parcel, (u*.8).astype(int)]
        tooth = np.cos(1.7*s + .3*across)
        rubber = 53 + 11*tooth + 6*np.sin(.83*across)
        edge = np.minimum(np.minimum(u-4, pitch-5-u), np.minimum(v-6, 42-v))
        mask = np.clip(edge+.5, 0, 1)
        paper = 145 + 28*paint[track, parcel, 0] + 7*np.sin(.51*s+.37*v)
        paper += 23*np.exp(-((u-8)/1.9)**2) - 32*np.exp(-((v-39)/1.25)**2)
        patch = (u > 12) & (u < 43) & (v > 11) & (v < 30)
        bars = np.where((v < 26) & (ink < .48), 35, 212)
        paper = np.where(patch, bars, paper)
        paper -= 36*((v > 33) & (v < 35) & (u < 31))
        luma = rubber + mask*(paper-rubber)
        luma = np.where(rail < 3, 135 + 54*np.cos(rail) + 12*np.sin(x*.2), luma)
        cb = 128 + mask*34*paint[track, parcel, 1]
        cr = 128 + mask*39*paint[track, parcel, 2]
        yield luma, cb, cr


def _canopy(x, y):
    """A printed cloth flexes in an uneven breeze, with a restrained upper seam."""
    # Sample a continuous print so the moving folds have subpixel displacement.
    tension = .15 + .85*(y/H)**.8
    seam = np.exp(-((y-4)/1.6)**2)
    for t in range(COUNT):
        wave = x/33 - .119*t + .57*np.cos(y/29 + .061*t)
        ripple = x/12 + y/24 - .18*t
        u = x + tension*(11*np.sin(wave) + 2.4*np.sin(ripple))
        v = y + tension*(4.7*np.cos(wave*.85) + 2.2*np.cos(ripple + .7))
        col = np.floor(u/38)
        dx = u % 38 - 19
        dy = (v + 19*(col % 2)) % 38 - 19
        angle = np.arctan2(dy, dx)
        radius = np.hypot(dx, dy)
        # Petals, a contrasting center and a thin border form the printed motif.
        edge = radius - 10.5 - 3.8*np.cos(5*angle+.4*col)
        petals = np.clip(.5-edge, 0, 1)
        heart = np.clip(4.2-radius, 0, 1)
        trim = np.exp(-((edge-1.7)/.82)**2)
        light = tension*(20*np.cos(wave) + 9*np.cos(ripple))
        thread = 4*np.cos(u*1.47) + 3*np.sin(v*1.79)
        luma = 165 - 66*petals + 85*heart - 48*trim + light + thread - 52*seam
        cb = 117 + 25*petals - 41*heart + 7*np.cos(wave)
        cr = 116 + 48*petals - 18*heart + 4*np.sin(ripple)
        yield luma, cb, cr


def render(name):
    """Generate 80 flattened uint8 pictures with 256 by 144 luma samples."""
    y, x = np.indices((H, W), dtype=np.float64)
    make = {"sorter": _sorter, "canopy": _canopy}[name]
    frames = []
    for luma, cb, cr in make(x, y):
        channels = [np.clip(np.rint(luma), 16, 235).ravel()]
        for plane in (cb, cr):
            samples = plane.reshape(H//2, 2, W//2, 2).mean(axis=(1, 3))
            channels.append(np.clip(np.rint(samples), 16, 240).ravel())
        frames.append(np.concatenate(channels).astype(np.uint8))
    return np.stack(frames)


def verify():
    """Check uniqueness and the exact set of changed frames after integer rounding."""
    for name in SCENES:
        src = render(name)
        originals = {frame.tobytes() for frame in src}
        if src.shape != (COUNT, W*H*3//2) or src.dtype != np.uint8 or len(originals) != COUNT:
            raise ValueError(f"Invalid raw source for {name}")
        for weight in (0, 5, 10, 15, 25):
            out = src.copy()
            expected = set()
            for lo, hi, step in SPANS:
                idx = np.arange(lo, hi)
                row = src[idx].astype(np.int32)*(100-weight)
                row += src[idx+step].astype(np.int32)*weight
                out[idx] = (row+50)//100
                if weight:
                    expected.update(range(lo, hi))
            actual = set(np.flatnonzero((src != out).any(axis=1)))
            if actual != expected or any(out[i].tobytes() in originals for i in expected):
                raise ValueError(f"Unexpected blend label for {name} at {weight}%")
            if len({frame.tobytes() for frame in out}) != COUNT:
                raise ValueError(f"Repeated output picture for {name} at {weight}%")


if __name__ == "__main__":
    verify()
    print("Raw source and blend labels verified.")
