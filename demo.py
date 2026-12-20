"""Generate a local edited pair and verify the native filters. Requires FFmpeg with libx264 on PATH."""
import argparse
import json
import subprocess
from pathlib import Path

ORDER = list(range(120))
del ORDER[27]
ORDER.insert(77, None)
EXPECTED = [(i, j) for j, i in enumerate(ORDER) if i is not None]


def ffmpeg(*args, data=None):
    return subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", *args],
                          input=data, stdout=subprocess.PIPE, check=True, timeout=60).stdout


def generate(folder):
    folder.mkdir()
    raw = ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=5",
                 "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1")
    size = 640 * 360 * 3 // 2
    assert len(raw) == size * 120
    black = bytes([16]) * (640 * 360) + bytes([128]) * (640 * 360 // 2)
    edit = b"".join(black if i is None else raw[i * size:(i + 1) * size] for i in ORDER)
    args = ("-f", "rawvideo", "-pixel_format", "yuv420p", "-s", "640x360", "-r", "24", "-i", "pipe:0")
    ffmpeg(*args, "-c:v", "ffv1", folder / "reference.mkv", data=raw)
    ffmpeg(*args, "-c:v", "libx264", "-crf", "24", "-threads", "2", folder / "edited.mp4", data=edit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--vmaf', action='store_true')
    args = parser.parse_args()
    binary = args.binary.resolve()
    folder = args.folder.resolve()
    generate(folder)
    ref, test = folder/'reference.mkv', folder/'edited.mp4'
    flags = ['--vmaf'] if args.vmaf else []
    subprocess.run(['python3', Path(__file__).with_name('compare.py'), binary, ref, test,
                    folder/'results', '--preview', *flags], check=True, timeout=90)
    report = json.loads((folder/'results/map.json').read_text())
    pairs = [(p['reference'], p['candidate']) for p in report['pairs']]
    assert pairs == EXPECTED, 'Unexpected frame map'
    assert [(g['side'], g['index']) for g in report['gaps']] == [('reference', 27), ('candidate', 77)]
    assert len(report['sections']) == 3
    import re
    def hashes(file):
        data = subprocess.check_output([binary, '-v', 'error', '-i', file, '-vf',
            'phash,metadata=print:key=lavfi.phash.hash:file=-', '-f', 'null', '-'], timeout=30)
        return [int(h, 16) for h in re.findall(rb'lavfi.phash.hash=([a-f0-9]{16})', data)]
    a, b = hashes(ref), hashes(test)
    assert len(a) == len(b) == 120
    assert [(a[i] ^ b[j]).bit_count() for i, j in pairs] == [p['distance'] for p in report['pairs']]
    def run(left, right, window=8):
        result = subprocess.run([binary, '-hide_banner', '-nostats', '-i', left, '-i', right,
            '-filter_complex', f'[0:v][1:v]phalign=window={window}[a][b]',
            '-map', '[a]', '-map', '[b]', '-f', 'null', '-'],
            capture_output=True, text=True, timeout=20, check=True)
        return [(int(x), int(y)) for x, y in re.findall(r'pair=\d+ reference=(\d+) candidate=(\d+)',result.stderr)]
    assert run(test, ref) == [(j, i) for i, j in pairs]
    assert run(ref, ref, 1) == [(i, i) for i in range(120)]
    blank = folder/'flat.mkv'
    ffmpeg('-f', 'lavfi', '-i', 'color=black:size=640x360:duration=1', '-c:v', 'ffv1', blank)
    assert not run(blank, blank)
    assert not run(ref, blank)
    print('PASS map, gaps, hash distances, reverse order, identity and flat controls')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions for this test.')
    main()
