"""Check SADD plane order, subsampling, bit depth and channel signs on raw input."""
import re
from pathlib import Path
import subprocess
import sys
import tempfile


def picture(fmt, width, height, index, delta):
    y = bytes(36 + 128 * ((j // 4 * 17 + index * 53) % 97 < 48) + delta
              for j in range(width * height))
    u, v = 100 + 2 * delta, 153 - delta
    if fmt.startswith('gray'):
        return bytes(c for p in y for c in (0, p)) if fmt == 'gray16le' else y
    if fmt in ('rgb24', 'bgr0'):
        return bytes(c for p in y for c in ((p, p, p) if fmt == 'rgb24' else (p, p, p, 0)))
    if fmt in ('yuyv422', 'uyvy422'):
        return bytes(c for a, b in zip(y[::2], y[1::2])
                     for c in ((a, u, b, v) if fmt == 'yuyv422' else (u, a, v, b)))

    sx = 4 if fmt in ('yuv410p', 'yuv411p') else 1 if fmt.startswith(('yuv444', 'yuv440')) else 2
    sy = 4 if fmt == 'yuv410p' else 2 if fmt.startswith(('yuv420', 'yuv440', 'nv12', 'nv21', 'p0')) else 1
    count = ((width + sx - 1) // sx) * ((height + sy - 1) // sy)
    if fmt.startswith(('nv', 'p')):
        data = y + bytes((v, u) if fmt == 'nv21' else (u, v)) * count
    else:
        data = y + bytes([u]) * count + bytes([v]) * count
    if fmt.endswith('le'):
        shift = 2 if fmt == 'yuv420p10le' else 8
        return b''.join((p << shift).to_bytes(2, 'little') for p in data)
    return data


def test(ff, folder, fmt):
    # Use odd dimensions for planar formats to exercise rounding at the edges.
    w, h = (37, 35) if fmt.startswith('yuv') else (32, 32)
    args = [ff, '-nostdin', '-nostats', '-hide_banner']
    for side, delta in [('ref', 0), ('cand', 4)]:
        path = folder / (side + '.raw')
        path.write_bytes(b''.join(picture(fmt, w, h, i, delta) for i in range(8)))
        args.extend(['-f', 'rawvideo', '-pix_fmt', fmt, '-s', f'{w}x{h}', '-i', path])
    args.extend(['-filter_complex', '[0:v][1:v]phalign=sadd=1[a][b]',
                 '-map', '[a]', '-map', '[b]', '-f', 'null', '-'])
    result = subprocess.run(args, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, (fmt, result.stderr)
    rows = re.findall(r'pair=\d+ reference=(\d+) candidate=(\d+) .*?sum_y=(-?\d+) sum_cb=(-?\d+) sum_cr=(-?\d+)', result.stderr)
    cb, cr = (0, 0) if fmt.startswith(('gray', 'rgb', 'bgr')) else (8, -4)
    assert [list(map(int, row)) for row in rows] == [[i, i, 256, 64 * cb, 64 * cr]
                                                     for i in range(8)], (fmt, rows, result.stderr[-840:])
    print('PASS', fmt, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions for this test.')
    with tempfile.TemporaryDirectory() as d:
        for name in ('yuv420p', 'yuv422p', 'yuv444p', 'yuv410p', 'yuv411p', 'yuv440p',
                     'yuv420p10le', 'yuv444p16le', 'nv12', 'nv21', 'nv16', 'p010le',
                     'p210le', 'p216le', 'yuyv422', 'uyvy422', 'gray', 'gray16le', 'rgb24', 'bgr0'):
            test(Path(sys.argv[1]).resolve(strict=True), Path(d), name)
