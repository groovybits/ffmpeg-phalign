"""Compare the native matcher with the optional FrameAlign pass on generated inputs."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from demo import EXPECTED, ffmpeg, generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ffmpeg', type=Path)
    parser.add_argument('framealign', type=Path)
    parser.add_argument('folder', type=Path, help='New test directory')
    parser.add_argument('--vmaf', action='store_true')
    args = parser.parse_args()
    base = args.folder.resolve()
    generate(base)
    ref, edit = base/'reference.mkv', base/'edited.mp4'
    compare = [sys.executable, Path(__file__).with_name('compare.py'), args.ffmpeg]
    rust = ['--framealign', args.framealign]
    flags = [*rust, '--phash', 'mean64', '--sadd', '--check-mixes', '--recover-overlays']
    metrics = ['psnr', 'ssim'] + (['vmaf'] if args.vmaf else [])

    def run(name, left, right, options, empty=False):
        output = base/name
        p = subprocess.run([*compare, left, right, output, *options,
                            *(['--vmaf'] if args.vmaf else [])], timeout=90)
        assert p.returncode == (2 if empty else 0), name
        result = json.loads((output/'map.json').read_text())
        assert len(result['pairs']) == result['matched']
        if empty:
            assert not (output/'psnr.txt').exists()
        else:
            for key in metrics:
                assert all(key in pair for pair in result['pairs'])
        return result

    for opts in (['--phash', 'mean64'], ['--check-mixes'], ['--recover-overlays']):
        out = base/'invalid'
        p = subprocess.run([*compare, ref, edit, out, *opts], capture_output=True, timeout=10)
        assert p.returncode == 2 and b'require --framealign' in p.stderr and not out.exists()

    native = run('native', ref, edit, [])
    tested = run('rust', ref, edit, flags)
    for report in (native, tested):
        assert [(p['reference'], p['candidate']) for p in report['pairs']] == EXPECTED
        assert [(g['side'], g['index']) for g in report['gaps']] == [('reference', 27), ('candidate', 77)]
    for field in metrics:
        assert [p[field] for p in native['pairs']] == [p[field] for p in tested['pairs']], field
    assert 'settings' not in native and 'possible_mixtures' not in native
    assert tested['settings']['phash'] == 'mean64' and tested['settings']['sadd']
    assert tested['settings']['check_mixes'] and tested['settings']['recover_overlays']
    assert tested['overlay']['recovered_left'] == [] and tested['possible_mixture_count'] == 0
    print('PASS 119 pairs, 2 gaps and exact per-pair parity for', ', '.join(metrics))

    plain = run('default', ref, edit, rust)
    explicit = run('median', ref, edit, [*rust, '--phash', 'median63'])
    assert explicit['settings']['phash'] == 'median63'
    assert plain['pairs'] == explicit['pairs'] and 'possible_mixtures' not in plain
    assert 'settings' not in plain

    # Replace three original pictures by a weighted blend with the next picture.
    raw = ffmpeg('-i', ref, '-an', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', 'pipe:1')
    data = bytearray(raw)
    size = 640 * 360 * 3 // 2
    for k in (32, 33, 34):
        i = size * k
        data[i:i+size] = bytes((3*a + b + 2) // 4
                               for a, b in zip(raw[i:i+size], raw[i+size:i+2*size]))
    mixed = base/'mixed.mkv'
    ffmpeg('-f', 'rawvideo', '-pixel_format', 'yuv420p', '-s', '640x360', '-r', '24',
           '-i', 'pipe:0', '-c:v', 'ffv1', mixed, data=data)
    for name, a, b in [('forward', ref, mixed), ('reverse', mixed, ref)]:
        m = run(name, a, b, flags)
        source = json.loads((base/name/'framealign.json').read_text())
        assert m['possible_mixtures'] == source['possible_mixtures']
        assert m['possible_mixture_count'] == len(m['possible_mixtures']) > 0
        assert all(x == y and x in (32, 33, 34) for x, y, _, _ in m['possible_mixtures'])
        assert [(p['reference'], p['candidate']) for p in m['pairs']] == [
            (i, i) for i in range(120) if i not in (32, 33, 34)]
        print('PASS', name, m['possible_mixture_count'], 'withheld blends and 117 scored pairs')

    flat = base/'flat.mkv'
    ffmpeg('-f', 'lavfi', '-i', 'color=black:size=640x360:duration=1', '-c:v', 'ffv1', flat)
    result = run('empty', flat, flat, flags, empty=True)
    assert result['pairs'] == [] and result['possible_mixtures'] == []
    print('PASS empty map, option validation and default hash behavior')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions for this test.')
    main()
