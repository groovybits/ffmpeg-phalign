# SPDX-License-Identifier: LGPL-2.1-or-later
"""Adversarial low-motion Akiyo 24→30 deliveries.

Set PYTHONPATH to the benchmark and cadence-repeat directories. The cache
must already contain both checked public CIF clips. Each case returns
(name, reference_path, delivery_path, pre_encode_identity_by_delivery).
Each source identity counts once, even after a deliberate freeze.
"""
from pathlib import Path

import bench
import controls
import media

Y = 352 * 288
SIZE = Y * 3 // 2
N = 48
FLOOR = 13 * 2**30


def _source(name, cache, root):
    row = bench.BY_ID[name]
    media.ensure(row['track'] == 'core' and row['split'] != 'reserve'
                 and row['file'] == f'{name}_cif.y4m', 'Expected public CIF input')
    return media.source(row, cache, root, True, FLOOR)


def _pictures(path, count, *filters):
    raw = media.ff('-i', path, *filters, '-frames:v', str(count),
                   '-fps_mode', 'passthrough', '-threads', '1',
                   '-pix_fmt', '+yuv420p', '-f', 'rawvideo', '-')
    media.ensure(len(raw) == SIZE * count, 'Unexpected CIF picture count or size')
    return [raw[n:n + SIZE] for n in range(0, len(raw), SIZE)]


def _verify(path, rate, count):
    # Verify the physical output clock without using decoded content as truth.
    lines = media.ff('-i', path, '-fps_mode', 'passthrough', '-threads', '1',
                     '-f', 'framemd5', '-').splitlines()
    pts = [int(line.split(b',')[2]) for line in lines if not line.startswith(b'#')]
    media.ensure(f'#tb 0: 1/{rate}'.encode() in lines and pts == list(range(count)),
                 'Unexpected frame count or clock in ' + path.name)


def _variants(a, later, crew):
    slots = controls.CLEAN

    def timeline(name, mapping):
        # None is a genuinely foreign picture. Keep original IDs for freezes.
        frames = [a[i] if i is not None else crew[j % len(crew)]
                  for j, i in enumerate(mapping)]
        return name, frames, mapping

    for step, name in [(-1, 'offset-minus-one'), (1, 'offset-plus-one')]:
        yield timeline(name, [i + step if 0 <= i + step < N else None for i in slots])

    # Insert one entire cycle of foreign material, then resume at the original
    # midpoint. Drop the last cycle so duration and rate alone reveal nothing.
    yield timeline('insert', slots[:30] + [None] * 5 + slots[30:55])
    yield timeline('replace', slots[:30] + [None] * 5 + slots[35:])
    yield timeline('freeze', slots[:30] + [slots[29]] * 5 + slots[35:])
    # The duplicate moves from the second to the third source picture.
    shifted = [4*k + i for k in range(6, 12) for i in (0, 1, 2, 2, 3)]
    yield timeline('one-phase-slip', slots[:30] + shifted[:5] + slots[35:])
    yield timeline('phase-reset', slots[:30] + shifted)
    yield 'same-shot-disjoint', [later[i] for i in slots], [None] * 60

    # Replace only the first single-delivery picture of cycle seven. A rule
    # that blindly follows its neighbors selects source 24 instead of 25.
    yield timeline('one-neighbor', slots[:30] + [25] + slots[31:])
    chroma = [a[i] for i in slots]
    chroma[30] = a[24][:Y] + a[23][Y:]
    yield 'one-chroma-lag', chroma, slots[:30] + [None] + slots[31:]

    for name, percentage, twins in [('twins-01', 1, True), ('singles-01', 1, False),
                                     ('all-04', 4, None), ('all-50', 50, None)]:
        pictures = a.copy()
        mapping = list(range(N))
        for i in range(N):
            if twins is not None and (slots.count(i) == 2) != twins:
                continue
            # The final donor points backward to stay within the reference.
            donor = i + 1 if i + 1 < N else i - 1
            mix = controls._mix(a[i], a[donor], percentage)
            # In quiet material, rounding a 1% blend can leave every byte
            # unchanged. Count it as a valid copy whenever that happens.
            if mix != a[i]:
                pictures[i], mapping[i] = mix, None
        expected = [mapping[i] for i in slots]
        media.ensure(None in expected, 'No changed deliveries in ' + name)
        yield name, [pictures[i] for i in slots], expected


def cases(root: Path, cache: Path):
    """Generate 14 equal-duration H.264 challenges in an empty scratch folder."""
    root, cache = Path(root).resolve(), Path(cache).resolve()
    media.room(root, FLOOR)
    source = _source('akiyo', cache, root)
    crew = _pictures(_source('crew', cache, root), 5)
    a, alt = root / 'challenge-a.mp4', root / 'challenge-later.mp4'
    for dest, start in [(a, 0), (alt, 144)]:
        filters = ['-vf', f'trim=start_frame={start},setpts=PTS-STARTPTS'] if start else []
        media.ff('-r', '24', '-i', source, *filters, '-frames:v', str(N),
                 '-pix_fmt', 'yuv420p', '-an', '-c:v', 'libx264', '-crf', '13',
                 '-threads', '2', dest)
        _verify(dest, 24, N)
    pictures = _pictures(a, N)
    ids = {frame: i for i, frame in enumerate(pictures)}
    media.ensure(len(ids) == N, 'Nonunique reference')
    clean = _pictures(a, 60, '-vf', 'fps=30')
    media.ensure([ids.get(frame) for frame in clean] == controls.CLEAN, 'Repeat phase changed')
    for name, frames, expected in _variants(pictures, _pictures(alt, N), crew):
        truth = [ids.get(frame) for frame in frames]
        media.ensure(len(truth) == 60 and truth == expected,
                     'Unexpected collision or delivery identity in ' + name)
        b = root / ('challenge-' + name + '.mp4')
        media.ff('-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '352x288',
                 '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264',
                 '-threads', '1', '-crf', '16', '-g', '250', b, data=b''.join(frames))
        _verify(b, 30, 60)
        yield name, a, b, truth
