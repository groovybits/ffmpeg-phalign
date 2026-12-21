# SPDX-License-Identifier: LGPL-2.1-or-later
"""Independent, deterministic 256x144 YUV inputs and delivery edits."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

N = 144
Y = 256*144
CASES = ('unaltered', 'joint', 'double', 'late_audio', 'video_only', 'audio_only',
         'silent', 'replaced', 'audio_loop', 'video_loop', 'hold', 'long_insert',
         'blend_5', 'dissolve', 'ticker', 'half_rate', 'depth_10_to_8', 'disjoint')
SCENES = ('scope', 'platform')
LEVELS = (27, 39)


def pictures(scene, seed, count=N):
    rng = np.random.default_rng(seed)
    y, x = np.indices((144, 256))
    tiles = rng.integers(38, 186, size=(24, 48))
    frames = []
    for t in range(count):
        if scene == 'scope':
            # The middle has one small moving tip on an otherwise quiet display.
            k = min(t, 23) + max(0, t-121)
            u = (x + k*4) % 256
            panel = tiles[y//6, u//6]
            lum = np.where((u % 28 == 0) | (y % 19 == 0), 172, 34+panel//3)
            c = 28 + t*7 % 193
            h = 24 + ((t*t + t*15)//29) % 92
            lum[(x-c)**2 + (y-h)**2 < 17] = 226
            lum[(x-c-4)**2 + (y-h-2)**2 < 8] = 16
            cb, cr = 105+panel//6, 145-panel//9
        else:
            # Textured background, nearer columns and a moving foreground bar.
            u = (x + 2*t + (y//14)) % 282
            panel = tiles[y//6, u//6]
            pillars = ((x + 5*t) % 78 < 9) & (y < 112)
            bar = (abs(y-98-((x+t)//37) % 9) < 9) & ((x-3*t) % 311 < 74)
            lum = np.where(bar, 224, np.where(pillars, 24, panel))
            cb = np.where(bar, 78, 160-panel//5)
            cr = np.where(pillars, 98, 92+panel//3)
        frames.append(np.concatenate([lum.ravel(), cb[::2, ::2].ravel(), cr[::2, ::2].ravel()]))
    video = np.array(frames, dtype='u1')
    assert len(set(map(bytes, video))) == count
    return video


def sound(seed, count=N):
    rng = np.random.default_rng(seed)
    k = np.arange(1600*count)
    hiss = rng.integers(-7400, 7400, size=len(k))
    carrier = (k % 163 - 81)*63
    pcm = (hiss+carrier).reshape(count, 1600)
    pcm[::11] //= 4
    return pcm


def build(scene, name):
    if scene not in SCENES or name not in CASES:
        raise ValueError((scene, name))
    seed = 670019 if scene == 'scope' else 492197
    a = pictures(scene, seed)
    x = sound(seed+1)
    base = list(range(N))
    cut = base[:47]+base[59:]
    path, events, changed = base, [], set()
    if name in ('joint', 'late_audio', 'video_only', 'silent', 'replaced',
                'audio_loop', 'depth_10_to_8'):
        path, events = cut, [47]
    elif name == 'double':
        path, events = base[:38]+base[44:93]+base[100:], [38, 87]
    elif name == 'video_loop':
        path, events = base[:84]+base[54:84]+base[84:], [114]
    elif name == 'hold':
        path, events = base[:68]+[67]*9+base[68:], [77]
    elif name == 'half_rate':
        path = base[::2]
    b, y = a[path].copy(), x[path].copy()
    if name in ('long_insert', 'disjoint'):
        count = 132 if name == 'long_insert' else N
        new = pictures('platform', seed+221, count)
        audio = sound(seed+222, count)
        if name == 'long_insert':
            b = np.vstack([a[:63], new, a[63:]])
            y = np.vstack([x[:63], audio, x[63:]])
            path, events = base[:63]+[None]*count+base[63:], [63+count]
        else:
            b, y, path = new, audio, [None]*count
    elif name == 'late_audio':
        y = x[base[:73]+base[85:]]
    elif name in ('video_only', 'half_rate'):
        y = x
    elif name == 'audio_only':
        y = x[cut]
    elif name == 'silent':
        y.fill(0)
    elif name == 'replaced':
        y = sound(seed+194, len(path))
    elif name == 'audio_loop':
        x = np.tile(x[:6], (N//6, 1))
        y = x[path]
    elif name in ('blend_5', 'dissolve'):
        for j in range(45, 64):
            percent = 5 if name == 'blend_5' else (j-44)*5
            other = j+1 if name == 'blend_5' else j+39
            b[j] = ((100-percent)*a[j].astype('u2')+percent*a[other].astype('u2')+50)//100
            changed.add(j)
        events = [64]
    elif name == 'ticker':
        for j, frame in enumerate(b):
            frame[:Y].reshape(144, 256)[119:128, 171-j:224-j] = 221
            changed.add(j)
    assert all(not np.array_equal(b[j], a[path[j]]) for j in changed)
    return a, b, x, y, path, changed, events, (15 if name == 'half_rate' else 30)


def eligible(ref, candidate, ids, changed):
    """Reconstruct correspondence from uncompressed picture bytes in both sources."""
    by_bytes = {bytes(row): i for i, row in enumerate(ref)}
    assert len(by_bytes) == len(ref) == N and len(ids) == len(candidate)
    observed = [by_bytes.get(bytes(frame)) for frame in candidate]
    assert observed == [None if j in changed else i for j, i in enumerate(ids)]
    counts = Counter(observed)
    return {(i, j) for j, i in enumerate(observed) if i is not None and counts[i] == 1}


def cases():
    """Yield one label set and source pair per edit, before the two CRF encodes."""
    for scene in SCENES:
        for case in CASES:
            ref, cand, x, y, ids, changed, events, rate = build(scene, case)
            gold = eligible(ref, cand, ids, changed)
            spec = dict(scene=scene, case=case, ids=ids, changed=sorted(changed), events=events,
                        fps=[30, rate], gold=sorted(gold))
            yield spec, (ref, cand), (x.astype('<i2'), y.astype('<i2'))


def digest():
    """Lock all raw sources, edits and intended compression parameters."""
    h = sha256(b'delivery72 v1: 256x144 yuv420p, 48kHz mono s16le, libx264 veryfast 1 thread, '
               b'A crf19 default GOP, B GOP41 sc_threshold=0, depth_10_to_8 via yuv420p10le + ffv1\n')
    h.update(json.dumps(LEVELS).encode())
    n = unique = modified = 0
    for spec, video, audio in cases():
        h.update(json.dumps(spec, sort_keys=True, separators=(',', ':')).encode())
        for track in (*video, *audio):
            h.update(sha256(track.tobytes()).digest())
        n += len(LEVELS)
        unique += len(spec['gold'])*len(LEVELS)
        modified += len(spec['changed'])*len(LEVELS)
    assert (n, unique, modified) == (72, 8264, 728)
    return h.hexdigest()


def verify():
    current = digest()
    expected = Path(__file__).with_suffix('.sha256').read_text().strip()
    if current != expected:
        raise ValueError('The 72-case source bytes or edit plan differ from the lock')
    return current


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    print(verify())
