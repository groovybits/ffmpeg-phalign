# SPDX-License-Identifier: LGPL-2.1-or-later
"""Additional disjoint windows within two public titles, outside the opening 48 frames.

Each intervention mixes every original with its in-window neighbor in the
specified direction before the second encode. The endpoint without a donor
and any picture unchanged after integer rounding retain their original IDs.
"""
from pathlib import Path

import challenges
import controls
import media


def cases(root, cache):
    """Yield name, 24 fps file, 30 fps file and exact source ID per delivery."""
    root, cache = Path(root).resolve(), Path(cache).resolve()
    media.room(root, challenges.FLOOR)
    for title, starts in [('akiyo', (60, 120, 180, 240)), ('crew', (120,))]:
        source = challenges._source(title, cache, root)
        for start in starts:
            tag = f'window-{title}-{start:03d}'
            a = root / (tag + '-a.mp4')
            media.ff('-r', '24', '-i', source, '-vf', f'trim=start_frame={start},setpts=PTS-STARTPTS',
                     '-frames:v', '48', '-pix_fmt', 'yuv420p', '-an', '-c:v', 'libx264',
                     '-crf', '13', '-threads', '2', a)
            challenges._verify(a, 24, 48)
            pictures = challenges._pictures(a, 48)
            ids = {pic: i for i, pic in enumerate(pictures)}
            slots = challenges._pictures(a, 60, '-vf', 'fps=30')
            media.ensure(len(ids) == 48 and [ids.get(p) for p in slots] == controls.CLEAN,
                         tag + ' needs distinct pictures and the expected 4:5 phase')
            variants = [('clean', 0)]
            if title == 'akiyo':
                variants.extend([('next-01', 1), ('prior-01', -1)])
            for label, step in variants:
                name = tag + '-' + label
                selected = pictures.copy()
                if step:
                    for i, pic in enumerate(pictures):
                        if 0 <= i + step < len(pictures):
                            mixed = controls._mix(pic, pictures[i + step], 1)
                            if mixed != pic:
                                media.ensure(mixed not in ids, 'Source collision in ' + name)
                                selected[i] = mixed
                frames = [selected[i] for i in controls.CLEAN]
                truth = [ids.get(pic) for pic in frames]
                media.ensure((None in truth) == bool(step), 'Unexpected intervention in ' + name)
                b = root / (name + '.mp4')
                media.ff('-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '352x288',
                         '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264',
                         '-threads', '1', '-crf', '16', '-g', '250', b, data=b''.join(frames))
                challenges._verify(b, 30, 60)
                yield name, a, b, truth
