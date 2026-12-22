# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change color timing or just one delivery where the prototype scored a match."""
import challenges
import controls
import interventions
import media


def cases(root, cache):
    path = challenges._source('akiyo', cache, root)
    a = root / 'probe-a.mp4'
    media.ff('-r', '24', '-i', path, '-frames:v', '48', '-pix_fmt', 'yuv420p',
             '-an', '-c:v', 'libx264', '-crf', '13', '-threads', '2', a)
    originals = challenges._pictures(a, 48)
    ids = {frame: i for i, frame in enumerate(originals)}
    slots = challenges._pictures(a, 60, '-vf', 'fps=30')
    media.ensure(len(ids) == 48 and [ids.get(x) for x in slots] == controls.CLEAN, 'Bad source IDs')
    # Probe every clean lock seen during development, plus one adjacent picture.
    y = challenges.Y
    for i in (18, 25, 26, 36, 37):
        positions = [j for j, k in enumerate(controls.CLEAN) if i == k]
        frame = originals[i]
        for donor in (i - 1, i + 1):
            other = originals[donor]
            for mode, alt in [('chroma', frame[:y] + other[y:]),
                              ('cb', frame[:y] + other[y:y + y//4] + frame[y + y//4:]),
                              ('cr', frame[:y + y//4] + other[y + y//4:]),
                              ('blend', controls._mix(frame, other, 1))]:
                media.ensure(alt not in ids, 'Perturbation collapsed before encoding')
                for count in range(1, len(positions) + 1):
                    if mode == 'blend' and count == len(positions):
                        continue  # Both copies tested in interventions.py.
                    pictures = slots.copy()
                    for j in positions[:count]:
                        pictures[j] = alt
                    name = f'{mode}-{i:02d}-from-{donor:02d}-count-{count}'
                    b = root / (name + '.mp4')
                    interventions._encode(b, pictures)
                    yield name, a, b, [ids.get(x) for x in pictures]
