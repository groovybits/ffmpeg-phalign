"""Two original quiet-motion fixtures for test_context-style comparisons.

Use the existing encode(path, frames, crf=None) helper at 30 fps. A source
index can identify only one frame on each side. None denotes a mixture.
Each row from cases() is independent of the selected compression level.
Run this module by itself to verify uncompressed fixture labels only.
"""
from collections import Counter

import numpy as np

W, H, COUNT = 256, 144, 80
SCENES = ('dial', 'parallax')
CRFS = (25, 36, 43)


def dial(x, y):
    # A thin pointer sweeps a small dial. The surrounding panel stays fixed.
    u, v = x - 91.5, y - 68.5
    radius = np.hypot(u, v)
    angle = np.arctan2(v, u)
    panel = 111 + 12*np.cos(x/30) + 10*np.sin((x+y)/37)
    panel += 21*np.tanh((x-182)/3) + 3*np.cos(y*1.41)
    panel -= 17*np.exp(-((radius-37)/1.8)**2)
    panel += 23*np.exp(-((radius-34)/0.9)**2)
    marks = np.maximum(0, np.cos(32*angle))**6
    panel -= 32*marks*np.exp(-((radius-30)/2.8)**2)
    panel += 8*np.exp(-((x-210)/14)**2-((y-102)/7)**2)
    cb, cr = 118 + 5*np.cos(y/22), 133 + 6*np.cos(x/21)
    for i in range(COUNT):
        theta = -2.7 + 0.026*i + 0.045*np.sin(0.19*i)
        axial = u*np.cos(theta) + v*np.sin(theta)
        cross = v*np.cos(theta) - u*np.sin(theta)
        needle = np.exp(-(cross/1.05)**2)*np.clip(27-axial, 0, 1)*np.clip(axial+4, 0, 1)
        tip = np.exp(-((axial-26)/2.6)**2-(cross/1.8)**2)
        yield panel - 35*needle - 9*tip, cb - 8*tip, cr + 23*tip


def parallax(x, y):
    # A nearly fixed distant skyline and a shallow foreground drift in
    # opposite directions. The drift slows down and accelerates again.
    for i in range(COUNT):
        far = x - .078*i + .34*np.sin(i*.086)
        near = x + .31*i + 1.6*np.sin(i*.155)
        horizon = 65 + 7*np.cos(far/21) + 3*np.sin(far/6.8)
        bank = 111 + 7*np.sin(near/14.1) + 2*np.cos(near/4.7)
        silhouette = .5 + .5*np.tanh((y-horizon)/1.35)
        shore = .5 + .5*np.tanh((y-bank)/.85)
        sky = 147 - .18*y + 9*np.sin(far/45)
        ridge = 16 + 6*np.sin(far/10) + 3*np.sin((far+2*y)/3.4)
        grass = 18 + 5*np.cos(near*.93 + y*.29) + 3*np.sin(near*.47 - y*.63)
        # A narrow reflection keeps weak mixtures distinct after 8-bit rounding.
        glint = 15*np.exp(-((x-56-1.13*i)/1.7)**2-((y-91)/1.2)**2)
        yield (sky - silhouette*ridge - shore*grass + glint,
               137 - 7*silhouette - 9*shore, 121 + 5*silhouette + 4*shore)


def render(scene):
    """Return 80 flattened 8-bit YUV420P pictures in frame order."""
    y, x = np.indices((H, W), dtype=float)
    factory = {'dial': dial, 'parallax': parallax}[scene]
    frames = []
    for luma, cb, cr in factory(x, y):
        planes = [luma.ravel(), cb[::2, ::2].ravel(), cr[::2, ::2].ravel()]
        frames.append(np.concatenate(planes).round().clip(16, 235).astype('uint8'))
    return np.array(frames)


def scenarios(src):
    """Yield name, reference, candidate, candidate labels in source coordinates."""
    ids = list(range(COUNT))
    yield 'clean', src, src, ids
    for name, order in [
        ('cuts', [i for i in ids if i >= 5 and i not in (28, 29, 56)]),
        ('hold', ids[:33] + [32]*5 + ids[33:]),
        ('offset_excursion', ids[:30] + ids[31:43] + [42] + ids[43:]),
    ]:
        yield name, src, src[order], order
    for name, first, count, direction, weight in [
        ('single_next_30', 39, 1, 1, 30),
        ('short_prev_25', 19, 5, -1, 25),
        ('long_next_15', 34, 21, 1, 15),
        ('edge_prev_20', 70, 10, -1, 20),
    ]:
        rows = np.arange(first, first+count)
        candidate = src.copy()
        mixed = src[rows].astype('int32')*(100-weight) + src[rows+direction].astype('int32')*weight
        candidate[rows] = (mixed+50)//100
        labels = ids.copy()
        labels[first:first+count] = [None]*count
        yield name, src, candidate, labels
    yield 'disjoint', src[::2], src[1::2], ids[1::2]
    # Equal offsets before and after an eight-frame interval in which
    # alternating samples share no underlying source pictures.
    left = ids[:26] + ids[26:42:2] + ids[42:]
    right = ids[:26] + ids[27:42:2] + ids[42:]
    yield 'bracketed_disjoint', src[left], src[right], right


def cases():
    """Yield scene, name, lhs, rhs, unique truth pairs, rhs labels."""
    for scene in SCENES:
        src = render(scene)
        lookup = {frame.tobytes(): i for i, frame in enumerate(src)}
        if src.shape != (COUNT, W*H*3//2) or len(lookup) != COUNT:
            raise ValueError(f'Invalid source in {scene}')
        for name, lhs, rhs, labels in scenarios(src):
            if [lookup.get(frame.tobytes()) for frame in rhs] != labels:
                raise ValueError(f'Invalid candidate labels in {scene}/{name}')
            ref = {lookup[frame.tobytes()]: i for i, frame in enumerate(lhs)}
            if len(ref) != len(lhs):
                raise ValueError(f'Repeated reference in {scene}/{name}')
            counts = Counter(labels)
            truth = {(ref[idx], j) for j, idx in enumerate(labels)
                     if idx in ref and counts[idx] == 1}
            yield scene, name, lhs, rhs, truth, labels


if __name__ == '__main__':
    lengths = [len(truth) for _, _, _, _, truth, _ in cases()]
    print(len(lengths), 'source comparisons with', sum(lengths), 'eligible pairs per CRF')
