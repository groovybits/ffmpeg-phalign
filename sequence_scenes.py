"""Procedural tests of repeated motion, source identity and long insertions.

Pictures are 256 by 144, limited-range planar YUV420P. Rows of an array
are frames. All labels refer to the original 80-picture sequence.
"""
from collections import Counter

import numpy as np


SCENES = ('reedbed', 'bindery')
W, H, COUNT = 256, 144, 80
CRFS = (24, 38)


def _pack(y, cb, cr):
    planes = [np.rint(y).clip(16, 235).ravel()]
    for chroma in (cb, cr):
        reduced = chroma.reshape(H//2, 2, W//2, 2).mean(axis=(1, 3))
        planes.append(np.rint(reduced).clip(16, 240).ravel())
    return np.concatenate(planes).astype(np.uint8)


def _reedbed(x, y):
    # Thin seed heads sway through nearly the same positions twice. Slightly
    # different stem lengths and an independent breeze break the symmetry.
    background = 154 + 13*np.cos(x/22+y/47) - .16*y - 22*np.tanh((y-98)/5)
    background += 3*np.sin(y*.37+x*.14)
    blue = 144 - .18*y
    red = 119 + .09*y
    for t in range(COUNT):
        luma, cb, cr = background.copy(), blue.copy(), red.copy()
        for k, root in enumerate((64, 85, 97, 128, 139, 160, 187)):
            top = 37 + (13*k) % 42
            h = (H-y)/(H-top)
            main = 8*np.sin(t*np.pi/18 + .49*k)
            fine = 1.7*np.cos(.086*t + 2.1*k)
            u = x - (root + (main+fine)*h*h - 4*h)
            fiber = np.clip(1.13-np.abs(u), 0, 1)*(y >= top)
            head = np.clip(1.6-((u/2.7)**2+((y-top)/10)**2), 0, 1)
            alpha = np.maximum(fiber, head)
            pigment = 50 + 11*k + 12*np.sin(1.23*y+u)
            luma += alpha*(pigment-luma)
            cb += alpha*(92-cb)
            cr += alpha*(148-cr)
        yield _pack(luma, cb, cr)


def _bindery(x, y):
    # A narrow shelf advances and reverses. Similar book spines compete
    # with one another. The small vertical bob is independent of translation.
    rng = np.random.default_rng(376154)
    embossing = rng.uniform(0, 1, (24, 8, 8))
    shelf = 80 + 8*np.sin(.26*y + .74*np.sin(x/11)) + 3*np.cos(1.3*y)
    for t in range(COUNT):
        u = x + 71 + 47*np.sin(.084*t) + .19*t
        v = y - 1.7*np.cos(.114*t+.4)
        index = (u//19).astype(int)
        dx = u % 19
        dy = v - 22 - (index % 3)*2
        block = (dy > 0) & (v < 123)
        spine = 124 + 28*np.sin(index*2.1) + 25*np.sin(.21*dx) - 42*(dx < 2)
        foil = ((dy % 65 < 2) | ((dy-5) % 65 < 1.5)) & (dx > 2)
        title = (dy > 14) & (dy < 49) & (dx > 4) & (dx < 16)
        ink = embossing[index, (dy//4.5).astype(int) % 8, (dx//1.5).astype(int) % 8]
        spine += 46*foil - 53*title*(ink > .45) + 5*np.sin(dy*1.43)
        lum = np.where(block, spine, shelf)
        # A narrow highlight moves even as the shelf changes direction.
        lum += 29*np.exp(-((x-51-1.71*t)/1.8)**2-((y-92)/12)**2)
        cb = np.where(block, 121+18*np.cos(1.4*index), 111)
        cr = np.where(block, 127+22*np.sin(1.8*index), 145)
        yield _pack(lum, cb, cr)


def render(name):
    factory = {'reedbed': _reedbed, 'bindery': _bindery}[name]
    y, x = np.indices((H, W), dtype=float)
    frames = np.stack(list(factory(x, y)))
    if frames.shape != (COUNT, W*H*3//2) or len(set(map(bytes, frames))) != COUNT:
        raise ValueError('Invalid or repeated source picture')
    return frames


def _filler():
    # An unrelated program with no source IDs. Its moving bars continue
    # across the two portions of the interruption.
    y, x = np.indices((H, W), dtype=np.int32)
    block = np.empty((630, W*H*3//2), dtype=np.uint8)
    for i, frame in enumerate(block):
        xband = (x + 3*i)//27
        yband = (y - 2*i)//21
        frame[:] = _pack(59+((xband+2*yband) % 5)*34,
                         86+(yband % 4)*23, 80+(xband % 6)*17)
    return block


def _editions(src):
    ids = list(range(COUNT))
    yield 'clean', ids, src, ids
    cut = [i for i in ids[5:] if i not in (27, 28, 53)]
    yield 'trim_drops', ids, src[cut], cut
    hold = ids[:38] + [37]*3 + ids[38:]
    yield 'hold', ids, src[hold], hold
    # A repeated strip with a one-code luma perturbation. Both occurrences
    # still carry the same original source IDs and neither is unique.
    near = ids[:44] + ids[38:44] + ids[44:]
    altered = src[near]
    altered[44:50, :W*H] ^= 1
    yield 'near_repeat', ids, altered, near
    # Copy an earlier sequence, then remove the same number of pictures.
    replay = ids[:46] + ids[12:21] + ids[46:54] + ids[63:]
    yield 'replay', ids, src[replay], replay
    for name, direction in (('drop_first', 1), ('hold_first', -1)):
        path = ids.copy()
        path[35:40] = [i+direction for i in range(35, 40)]
        yield name, ids, src[path], path
    for weight, step in ((5, 1), (15, -1)):
        candidate = src.copy()
        labels = ids.copy()
        for lo, hi in ((8, 9), (24, 29), (46, 66)):
            rows = np.arange(lo, hi)
            pixels = src[rows].astype(np.int32)*(100-weight) + src[rows+step].astype(np.int32)*weight
            candidate[rows] = (pixels+50)//100
            labels[lo:hi] = [None]*(hi-lo)
        yield f'blend_{weight}', ids, candidate, labels
    yield 'disjoint', ids[::2], src[1::2], ids[1::2]
    # A disjoint interior bounded by true anchors at either end.
    a = ids[:25] + ids[25:49:2] + ids[49:]
    b = ids[:25] + ids[26:49:2] + ids[49:]
    yield 'disjoint_middle', a, src[b], b
    filler = _filler()
    right = np.concatenate((filler[:600], src[:40], filler[600:], src[40:]))
    yield 'lead_600_insert_30', ids, right, [None]*600+ids[:40]+[None]*30+ids[40:]


def cases():
    """Yield (scene, test, reference, candidate, reference IDs, candidate IDs)."""
    for name in SCENES:
        src = render(name)
        lookup = {bytes(frame): i for i, frame in enumerate(src)}
        for test, left, candidate, right in _editions(src):
            check = candidate
            if test == 'near_repeat':
                check = candidate.copy()
                check[44:50, :W*H] ^= 1
                if any(bytes(f) in lookup for f in candidate[44:50]):
                    raise ValueError('Perturbed copy coincides with a source frame')
            if len(set(left)) != len(left) or [lookup.get(bytes(f)) for f in check] != right:
                raise ValueError(f'Source labels disagree with raw pictures in {name}/{test}')
            if test == 'lead_600_insert_30' and len(right) != 710:
                raise ValueError('Wrong interruption length')
            yield name, test, src[left], candidate, left, right


def labels(left, right):
    """Keep ambiguous copies distinct from unique matches and off-map pairs."""
    counts = Counter(right)
    source = {v: i for i, v in enumerate(left)}
    truth, repeated = set(), set()
    for j, v in enumerate(right):
        if v in source:
            (truth if counts[v] == 1 else repeated).add((source[v], j))
    return truth, repeated


if __name__ == '__main__':
    counts = [len(labels(left, right)[0]) for _, _, _, _, left, right in cases()]
    print(len(counts), 'raw comparisons verified')
