# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generate the frozen beta A/V comparison plan. No matching code is run here."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from importlib.util import find_spec
from pathlib import Path

import numpy as np

COUNT, EXTRA, BLOCK = 90, 144, 1600
SOURCES = ('beacon', 'traffic')
LOCK = Path(__file__).with_suffix('.sha256')


def pictures(scene):
    """A tiny moving beacon on a fixed panel, or two textured layers sliding past."""
    y, x = np.indices((144, 256), dtype=np.int32)
    seed = 1509347 + SOURCES.index(scene)
    tile = (np.random.PCG64(seed).random_raw((48, 64)) % 126).astype('i4') + 53
    result = []
    for k in range(COUNT + EXTRA):
        # Both sources contain ordinary motion before and after the central edit.
        quiet = scene == 'beacon' and 12 <= k < 78
        t = 11 if quiet else k
        shift = np.where((x + y // 2) % 100 < 36, -3*t, 2*t)
        panel = tile[((y+t)//6) % 48, ((x+shift)//7) % 64]
        cx, cy = 16 + (3*k) % 220, 25 + abs(k % 138 - 69)
        dist = (x-cx)**2 + (y-cy)**2
        light = dist <= 20
        lum = np.where(light, np.where(dist < 7, 25, 229), panel)
        u = np.where(light, 64, 91+panel//5)
        v = np.where(light, 188, 156-panel//6)
        result.append(np.concatenate((lum.ravel(), u[::2, ::2].ravel(),
                                      v[::2, ::2].ravel())))
    assert len(set(map(bytes, result))) == len(result)
    return np.asarray(result, dtype='u1')


def cases():
    """IDs name 30 Hz source ticks. Audio edits operate on 1,600-sample blocks."""
    base = list(range(COUNT))
    cut = base[:30]+base[39:]
    double = base[:24]+base[30:60]+base[69:]
    gap = base[:39]+list(range(COUNT, COUNT+EXTRA))+base[39:]
    repeat = base[:50]+base[25:37]+base[50:]
    # A negative sound tick indicates silence. Replacement uses independent PCM.
    designs = [
        ('intact', base, base),
        ('joint', cut, cut),
        ('picture_only', cut, base),
        ('sound_only', base, cut),
        ('delayed_cut', cut, base[:45]+base[54:]),
        ('silence', cut, [-1]*len(cut)),
        ('replace', cut, list(range(COUNT, COUNT+len(cut)))),
        ('two_cuts', double, double),
        ('long_insert', gap, gap),
        ('repeat', repeat, repeat),
        ('blend5', cut, cut),
        ('half_rate', base[::2], base),
    ]
    for scene in SOURCES:
        frames = pictures(scene)
        rng = np.random.PCG64(481927 + SOURCES.index(scene))
        pcm = (rng.random_raw((len(frames), BLOCK)) % 21001).astype('i4') - 10500
        pcm = np.vstack((pcm, np.zeros((1, BLOCK), dtype='i4'))).astype('<i2')
        for name, ids, sound in designs:
            edited = list(range(34, 44)) if name == 'blend5' else []
            right = frames[ids]
            for j in edited:
                i = ids[j]
                right[j] = (95*frames[i].astype('u2') + 5*frames[i+1].astype('u2') + 50)//100
                assert not np.array_equal(right[j], frames[i])
            step = 2 if name == 'half_rate' else 1
            events = {}
            for stream, path, stride in [('picture', ids, step), ('sound', sound, 1)]:
                for j in range(1, len(path)):
                    if path[j] >= 0 and path[j] != path[j-1]+stride:
                        events.setdefault(j*stride, []).append(stream)
            cuts = [[k, '+'.join(events[k])] for k in sorted(events)]
            spec = dict(scene=scene, case=name, crf=[20, 33], fps=[30, 30//step],
                        video_ids=ids, pcm_ids=sound, altered=edited, cuts=cuts)
            yield spec, (frames[:COUNT], right), (pcm[:COUNT], pcm[sound])


def eligible(spec):
    ids = spec['video_ids']
    counts = Counter(ids)
    return {(i, j) for j, i in enumerate(ids) if i < COUNT and
            counts[i] == 1 and j not in spec['altered']}


def manifest():
    # Commit source bytes, edit paths, compression settings and original search rules.
    entries = []
    for spec, video, audio in cases():
        payload = [sha256(np.ascontiguousarray(arr)).hexdigest() for arr in (*video, *audio)]
        entries.append(dict(**spec, raw_sha256=payload, eligible=len(eligible(spec))))
    helpers = ('dual_hints.py', 'compressed_hints.py', 'sound_hints.py')
    hashes = {}
    for name in helpers:
        code = Path(find_spec(name[:-3]).origin).read_bytes()
        hashes[name] = sha256(code.replace(b'\r\n', b'\n')).hexdigest()
    return json.dumps(dict(schema=1, fixtures=entries, selectors_sha256=hashes,
                           format='256x144 yuv420p libx264 veryfast, PCM s16le mono 48000',
                           arms=['released', 'picture', 'assisted'], slots=2,
                           score_order=['altered', 'wrong_time', 'ambiguous', 'correct'],
                           recovery='first unique pair on B from edit to next edit or end',
                           flags='relock texture blend_guard context guard_replays guard_chroma',
                           codec='one thread, MKV, x264 default GOP',
                           directions=['forward', 'reverse']),
                      sort_keys=True, separators=(',', ':'))+'\n'


def verify():
    value = sha256(manifest().encode()).hexdigest()
    if LOCK.read_text().strip() != value:
        raise ValueError('The source plan or search helpers differ from the frozen manifest')
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print(verify()+'\n' if args.check else manifest(), end='')
