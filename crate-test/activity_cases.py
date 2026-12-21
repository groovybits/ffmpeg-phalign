# SPDX-License-Identifier: LGPL-2.1-or-later
"""Additional short replays and a changed take, all 90 source frames at 30 fps."""
from hashlib import sha256
import json

import numpy as np


def cases():
    y, x = np.indices((144, 256), dtype=np.int32)
    for scene, seed in [('needle', 846207), ('parallax', 784213)]:
        rng = np.random.PCG64(seed)
        cells = (rng.random_raw((36, 64)) % 131).astype('i4') + 49
        frames = []
        for t in range(90):
            offset = 0 if scene == 'needle' else t
            texture = cells[((y + offset) // 5) % 36,
                            ((x + np.where(y < 64, -2, 4)*offset) // 6) % 64]
            noise = (rng.random_raw(y.shape) % 7).astype('i4') - 3
            px, py = 18 + 2*t, 24 + abs(2*(t % 72)-72)
            edge = np.abs(x-px) + 2*np.abs(y-py)
            luma = np.where(edge < 10, np.where(edge < 5, 25, 227), texture) + noise
            u = np.where(edge < 10, 193, 85+texture//4)
            v = np.where(edge < 10, 58, 158-texture//6)
            frames.append(np.concatenate([luma.ravel(), u[::2, ::2].ravel(), v[::2, ::2].ravel()]))
        source = np.asarray(frames, dtype='u1')
        pcm = ((rng.random_raw((90,1600)) % 22001).astype('i4') - 11000).astype('<i2')
        for case, length in [('clean',0), ('short',5), ('six',6), ('longer',12), ('similar',0)]:
            original = source.copy()
            if case == 'similar':
                # Same trajectory, second take has a persistent 10x10 identifier in BOTH streams.
                original[55:67] = original[22:34]
                original[55:67, :256*144].reshape(12,144,256)[:, 12:22, 185:195] = 231
            assert len(set(map(bytes, original))) == len(original)
            ids = list(range(55)) + list(range(22,22+length)) + list(range(55,90))
            spec = dict(scene=scene, case=case, crf=[20,33], fps=[30,30], video_ids=ids,
                        pcm_ids=ids, altered=[], cuts=[[55,'picture+sound'],[55+length,'picture+sound']] if length else [])
            yield spec, (original, original[ids]), (pcm, pcm[ids])


def digest():
    h = sha256()
    for spec, video, audio in cases():
        h.update(json.dumps(spec, sort_keys=True).encode())
        for track in (*video, *audio):
            h.update(track.tobytes())
    return h.hexdigest()


if __name__ == '__main__':
    print(digest())
