"""Native PHAlign regression. Run python3 test_exact_gap.py ./ffmpeg-phalign."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def picture(index):
    # Two distinct pictures share a narrow bar. Their 16x16 grid cost is only 64.
    start = 4 * (1 if index == 2 else index)
    y = bytearray(176 if start <= x < start + 4 else 48 for x in range(32)) * 32
    if index == 2:
        y[0] += 64
    return bytes(y) + bytes([128]) * 512


def check(ff, folder, name, a, b, expected):
    inputs = []
    outputs = []
    for lane, frames in enumerate((a, b)):
        path = folder / f'in{lane}.yuv'
        path.write_bytes(b''.join(frames))
        inputs.extend(['-f', 'rawvideo', '-pixel_format', 'yuv420p', '-video_size', '32x32',
                       '-framerate', '60', '-i', str(path)])
        outputs.extend(['-map', f'[out{lane}]', '-c:v', 'rawvideo', '-threads', '1',
                        '-fps_mode', 'passthrough', '-f', 'rawvideo', str(folder / f'out{lane}.yuv')])
    for mode in ('', '=sadd=1'):
        graph = f'[0:v][1:v]phalign{mode}[out0][out1]'
        proc = subprocess.run([ff, '-hide_banner', '-nostdin', '-nostats', '-y', *inputs,
                               '-filter_complex', graph, *outputs],
                              check=True, capture_output=True, text=True, timeout=15)
        actual = [tuple(map(int, row)) for row in re.findall(
            r'\bpair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+)', proc.stderr)]
        assert actual == [(n, i, j, 0) for n, (i, j) in enumerate(expected)], (name, mode, actual)
        for lane, frames in enumerate((a, b)):
            output = (folder / f'out{lane}.yuv').read_bytes()
            assert output == b''.join(frames[p[lane]] for p in expected), (name, mode, lane)


def main(ff, folder):
    frames = list(map(picture, range(6)))
    all_pairs = [(i, i) for i in range(6)]
    anchors = [(i, i) for i in (0, 3, 4, 5)]
    check(ff, folder, 'identical', frames, frames, all_pairs)
    shifted = [picture(6)] + frames
    check(ff, folder, 'trim', shifted, frames, [(i + 1, i) for i in range(6)])
    check(ff, folder, 'reverse', frames, shifted, [(i, i + 1) for i in range(6)])
    check(ff, folder, 'missing', frames, frames[:1] + frames[2:],
          [(0, 0), (3, 2), (4, 3), (5, 4)])
    repeated = frames[:2] + frames[1:]
    check(ff, folder, 'repeated', repeated, repeated, [(i, i) for i in (0, 4, 5, 6)])
    check(ff, folder, 'no preceding anchor', frames[1:], frames[1:], [(i, i) for i in (2, 3, 4)])
    check(ff, folder, 'no following anchor', frames[:3], frames[:3], [(0, 0)])
    for plane, offset in [('Y', 1), ('Cb', 1024), ('Cr', 1535)]:
        other = frames.copy()
        changed = bytearray(other[1])
        changed[offset] ^= 1
        other[1] = bytes(changed)
        check(ff, folder, f'{plane} mismatch', frames, other, anchors)
    print('PASS exact pictures, trims, missing frames, repeats, boundary guards and plane changes')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions for this test.')
    with tempfile.TemporaryDirectory() as d:
        main(Path(sys.argv[1]).resolve(strict=True), Path(d))
