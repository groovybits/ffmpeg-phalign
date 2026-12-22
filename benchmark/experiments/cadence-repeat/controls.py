# SPDX-License-Identifier: LGPL-2.1-or-later
"""Synthetic 4:5 cadence controls with truth taken before candidate compression.

Each case has 48 distinct A pictures and 60 B deliveries. A B slot is eligible
for its exact source picture, including a deliberate freeze on an adjacent
source. Foreign, blended and split-channel pictures have no exact source.
Only count an A picture once even if several B slots contain that picture.
"""
from pathlib import Path
import subprocess

WIDTH, HEIGHT = 640, 360
Y = WIDTH * HEIGHT
SIZE = Y * 3 // 2
CLEAN = [4 * cycle + i for cycle in range(12) for i in (0, 1, 1, 2, 3)]


def _ff(*args, data=None):
    command = ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-xerror',
               '-filter_threads', '1', '-n', *args]
    return subprocess.run(command, input=data, stdout=subprocess.PIPE, check=True,
                          timeout=30).stdout


def _pictures(data, count):
    if len(data) != SIZE * count:
        raise ValueError('Expected complete YUV420p pictures')
    return [data[i:i + SIZE] for i in range(0, len(data), SIZE)]


def _clip(pattern):
    return ['-f', 'lavfi', '-i', f'{pattern}=size={WIDTH}x{HEIGHT}:rate=24:duration=2']


def _mix(a, b, percent):
    # Apply identical mixing weights on Y, U and V with half-up rounding.
    return bytes(((100 - percent) * x + percent * y + 50) // 100
                 for x, y in zip(a, b))


def _variants(a, foreign):
    # Different repeat phase after a clean midpoint edit.
    shifted = CLEAN[:30] + [4*k + i for k in range(6, 12) for i in (0, 1, 2, 2, 3)]
    yield 'phase-reset', [a[i] for i in shifted], shifted
    yield 'unrelated', [foreign[i] for i in CLEAN], [None] * 60

    def mutate(name, replacement, offsets=(1, 2), cycles=range(12), source=None):
        pictures = [a[i] for i in CLEAN]
        expected = CLEAN.copy()
        for cycle in cycles:
            i = 4 * cycle + 1
            picture = replacement(i)
            for offset in offsets:
                j = 5 * cycle + offset
                pictures[j] = picture
                expected[j] = source(i) if source else None
        return name, pictures, expected

    # A cadence predictor that fills every repeated hole would add a wrong
    # match on each of these twins. Keep the true adjacent ID in the truth.
    for step, name in [(-1, 'previous'), (1, 'next')]:
        yield mutate('twins-' + name, lambda i: a[i + step], source=lambda i: i + step)
    yield mutate('twins-foreign', lambda i: foreign[i])
    # One interrupted cycle amid eleven genuine repeats tests local evidence.
    yield mutate('one-foreign', lambda i: foreign[i], cycles=[5])
    for pct in (50, 12, 4, 1):
        yield mutate(f'twins-blend-{pct:02d}', lambda i: _mix(a[i], a[i + 1], pct))
    # Same luma as the prediction, earlier chroma. Keep this strict
    # picture-identity case separate from a luma-only timing evaluation.
    yield mutate('twins-chroma-lag', lambda i: a[i][:Y] + a[i - 1][Y:])
    # A fixed first/last tie-break cannot pass both versions by slot alone.
    for offset in (1, 2):
        yield mutate(f'slot-{offset}-blend', lambda i: _mix(a[i], a[i + 1], 12),
                     offsets=[offset])


def cases(root):
    """Write unique local files in root and yield (name, A path, B path, truth)."""
    root = Path(root).resolve()
    source = root / 'controls-reference.mp4'
    _ff(*_clip('testsrc2'), '-an', '-c:v', 'libx264', '-crf', '13', '-threads', '2', source)
    read = ['-threads', '1', '-i', source]
    raw = ['-pix_fmt', 'yuv420p', '-threads', '1', '-f', 'rawvideo', 'pipe:1']
    a = _pictures(_ff(*read, *raw), 48)
    ids = {picture: i for i, picture in enumerate(a)}
    if len(ids) != 48:
        raise ValueError('Nonunique source pictures')
    actual = _pictures(_ff(*read, '-vf', 'fps=30', *raw), 60)
    if [ids.get(f) for f in actual] != CLEAN:
        raise ValueError('Unexpected FFmpeg repeat phase')
    del actual
    foreign = _pictures(_ff(*_clip('testsrc'), *raw), 48)
    for name, pictures, expected in _variants(a, foreign):
        truth = [ids.get(f) for f in pictures]
        if truth != expected or len(truth) != 60:
            raise ValueError(f'{name}: generated pictures disagree with the intervention')
        b = root / ('controls-' + name + '.mp4')
        _ff('-f', 'rawvideo', '-pixel_format', 'yuv420p', '-video_size', f'{WIDTH}x{HEIGHT}',
            '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264', '-crf', '16',
            '-threads', '1', b, data=b''.join(pictures))
        # Validate decoded count and clock, without inferring IDs after lossy coding.
        frames = _ff('-threads', '1', '-i', b, '-fps_mode', 'passthrough',
                     '-threads', '1', '-f', 'framemd5', 'pipe:1').splitlines()
        pts = [int(row.split(b',')[2]) for row in frames if not row.startswith(b'#')]
        if b'#tb 0: 1/30' not in frames or pts != list(range(60)):
            raise ValueError(f'{name}: unexpected decoded count or cadence')
        yield name, source, b, truth
