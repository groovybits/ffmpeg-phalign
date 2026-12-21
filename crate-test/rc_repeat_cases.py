# SPDX-License-Identifier: LGPL-2.1-or-later
"""Independent replay and second-take controls for beta_eval. No matcher calls."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np


LOCK = Path(__file__).with_suffix('.sha256')
W, H, N, BLOCK = 256, 144, 90, 1600
Y = W * H
SCENES = ('sweep', 'tram')

# name, first frame of borrowed motion, length, destination, detail,
# audio edit, reference CRF, candidate CRF. All frame positions are zero-based.
# For an inserted replay the destination precedes that source position.
# For distinct takes, both sources carry the same marked take unless "edit_".
PLAN = (
    ('control',    0,  0,  0, None,     'joint',   22, 33),
    ('replay4',   66,  4, 16, None,     'replace', 19, 31),
    ('replay5',   18,  5, 48, None,     'joint',   22, 34),
    ('adjacent6', 34,  6, 40, None,     'silence', 21, 32),
    ('replay13',  27, 13, 61, None,     'straight',24, 36),
    ('stamp5',    18,  5, 48, 'stamp',  'joint',   22, 34),
    ('tint5',     18,  5, 48, 'tint',   'joint',   22, 34),
    ('weak',      29, 11, 65, 'weak',   'silence', 20, 33),
    ('fade',      16,  8, 53, 'fade',   'replace', 24, 36),
    ('color',     25, 12, 64, 'color',  'decoy',   21, 32),
    ('edit_stamp',18,  5, 48, 'stamp',  'joint',   22, 34),
    ('edit_color',25, 12, 64, 'color',  'decoy',   21, 32),
)


def pictures(scene):
    """Moving scope trace over a fixed panel, or foreground posts passing a skyline."""
    y, x = np.indices((H, W), dtype=np.int32)
    rng = np.random.PCG64(8570101 + SCENES.index(scene))
    field = (rng.random_raw((23, 37)) % 105).astype('i4') + 60
    heights = (rng.random_raw(31) % 56).astype('i4') + 26
    result = []
    for t in range(N):
        if scene == 'sweep':
            # Low motion with larger changes near the ends of the recording.
            scroll = 3 * (max(0, 10-t) + min(0, 80-t))
            panel = field[y//7, ((x+scroll)//8) % 37]
            grid = ((x % 32) == 0) | ((y % 24) == 0)
            yy = (panel + 2*np.roll(panel, 3, axis=1))//3 + 12*grid
            d = x - (34+2*t)
            r = y - (44 + abs((t*3) % 108-54))
            line = (d >= -14) & (d <= 1) & (np.abs(r+d//2) <= 1)
            yy = np.where(line, 218, np.where(d*d+r*r < 23, 31, yy))
            cb, cr = np.where(line, 61, 145-yy//6), np.where(line, 82, 98+yy//5)
        else:
            u = x + 2*t
            b = (u//17) % 31
            wall = y >= heights[b]
            windows = ((u % 17) % 7 < 3) & (y % 11 < 6)
            street = 107 + (x//40)
            yy = np.where(wall, 43+heights[b]+65*windows, 188-y//2)
            yy = np.where(y > street, 64+((x+5*t) % 49 < 20)*51, yy)
            yy = np.where((x+7*t) % 73 < 5, 34, yy)
            cb, cr = np.where(wall, 83+yy//4, 172), np.where(wall, 162-yy//5, 91)
        grain = (rng.random_raw(y.shape) % 9).astype('i4') - 4
        result.append(np.concatenate(((yy+grain).ravel(), cb[::2, ::2].ravel(),
                                      cr[::2, ::2].ravel())))
    return np.asarray(result, dtype='u1')


def marked(source, detail, scene, edit=False):
    """Change only one small region. The motion and grain are copied exactly."""
    dest = source.copy()
    x, y = (18, 112) if scene == 'sweep' else (198, 14)
    if detail in ('color', 'tint'):
        # Change only chroma. Chroma samples have half resolution on each axis.
        side = 6 if detail == 'color' else 4
        planes = dest[:, Y:].reshape(len(dest), 2, H//2, W//2)
        for i, value in enumerate((189, 63) if edit else (62, 201)):
            planes[:, i, y//2:y//2+side, x//2:x//2+side] = value
    else:
        side = 8 if detail == 'stamp' else 12
        plane = dest[:, :Y].reshape(len(dest), H, W)
        patch = plane[:, y:y+side, x:x+side]
        if detail == 'stamp':
            patch[:] = 29 if edit else 225
        else:
            assert detail in ('weak', 'fade')
            strength = 12 if detail == 'weak' else np.arange(1, len(dest)+1)[:, None, None]*6
            # A soft burn-in which remains distinct even on its first frame.
            patch[:] = np.minimum(235, patch.astype('i4') + strength)
    return dest


def cases():
    for scene in SCENES:
        pixels = pictures(scene)
        rng = np.random.PCG64(3509478 + SCENES.index(scene))
        pcm = ((rng.random_raw((N*3, BLOCK)) % 19001).astype('i4')-9500).astype('<i2')
        for name, src, length, dst, detail, sound, a, b in PLAN:
            if scene == 'tram' and length:
                # Reverse the order of the two visits, preserving forward motion.
                src, dst = N-src-length, N-dst-(length if detail else 0)
            ref = pixels.copy()
            ids = list(range(N))
            altered = []
            if detail:
                take = slice(src, src+length)
                changed = slice(dst, dst+length)
                ref[changed] = marked(ref[take], detail, scene)
                # Remove a short, unrelated section between takes. Neither the
                # same index nor a single constant offset can match both takes.
                start = min(src, dst)+length+2
                del ids[start:start+7]
                enc = ref[ids]
                if name.startswith('edit_'):
                    altered = [j for j, i in enumerate(ids) if dst <= i < dst+length]
                    enc[altered] = marked(ref[take], detail, scene, edit=True)
            else:
                ids[dst:dst] = list(range(src, src+length))
                enc = ref[ids]

            audio_ids = ids.copy()
            if sound == 'decoy':
                audio_ids = [src+i-dst if dst <= i < dst+length else i for i in ids]
            elif sound == 'straight':
                audio_ids = list(range(len(ids)))
            elif sound == 'replace':
                audio_ids = list(range(N, N+len(ids)))
            elif sound == 'silence':
                audio_ids = [-1]*len(ids)
            else:
                assert sound == 'joint'
            track = np.zeros((len(ids), BLOCK), dtype='<i2') if sound == 'silence' else pcm[audio_ids]
            events = {}
            for key, path in [('picture', ids), ('sound', audio_ids)]:
                for j in range(1, len(path)):
                    if path[j] >= 0 and path[j] != path[j-1]+1:
                        events.setdefault(j, []).append(key)
            cuts = [[k, '+'.join(events[k])] for k in sorted(events)]
            spec = dict(scene=scene, case=name, crf=[a, b], fps=[30, 30],
                        video_ids=ids, pcm_ids=audio_ids, altered=altered, cuts=cuts)
            yield spec, (ref, enc), (pcm[:N], track)


def digest():
    h = sha256(b'rc_repeat_cases v1, 256x144 yuv420p, libx264 veryfast threads=1, 48k mono s16le\n')
    for spec, video, audio in cases():
        h.update(json.dumps(spec, sort_keys=True, separators=(',', ':')).encode())
        for track in (*video, *audio):
            h.update(sha256(track.tobytes()).digest())
    return h.hexdigest()


def verify():
    value = digest()
    if LOCK.read_text().strip() != value:
        raise ValueError('Replay holdout differs from its pinned source plan')
    return value


if __name__ == '__main__':
    if sys.argv[1:] == ['--digest']:
        print(digest())
    elif sys.argv[1:] in ([], ['--check']):
        print(verify())
    else:
        raise SystemExit('Use --check to verify or --digest to print the generated digest')
