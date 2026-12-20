"""Check that tagged 4:2:0 inputs have the same hashes through both paths."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from test_motion_windows import check_filter, test_detail as fixture

GRAPH = '[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1[r][c]'
SIZE = 640 * 360 * 3 // 2


def command(args, **kw):
    return subprocess.run(args, capture_output=True, check=True, timeout=90, **kw)


def generate(root, matrix):
    files = []
    tags = [] if not matrix else ['-colorspace', matrix, '-color_primaries', matrix, '-color_trc', matrix]
    for name, codec in [('source', ['ffv1']), ('target', ['libx264', '-crf', '24', '-preset', 'fast'])]:
        path = root/f'{matrix}-{name}.mkv'
        command(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'lavfi',
                 '-i', 'testsrc2=size=640x360:rate=24', '-frames:v', '48', '-pix_fmt', 'yuv420p',
                 '-color_range', 'tv', *tags, '-c:v', *codec, '-threads', '1', path])
        files.append(path)
    return files


def original_frames(ff, a, b, pairs):
    # Verify the first output against the decoded pictures selected from its
    # source. Reversing the inputs tests both files as the first output.
    raw = command(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', a, '-an',
                   '-pix_fmt', 'yuv420p', '-threads', '1', '-fps_mode', 'passthrough',
                   '-f', 'rawvideo', '-']).stdout
    assert len(raw) == SIZE * 48
    run = command([ff, '-nostdin', '-v', 'error', '-xerror', '-threads', '1', '-i', a,
                   '-threads', '1', '-i', b, '-filter_complex', GRAPH+';[c]nullsink',
                   '-map', '[r]', '-threads', '1', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'])
    assert run.stdout == b''.join(raw[i*SIZE:(i+1)*SIZE] for i, _, _ in pairs)


def previous(ff, a, b, pairs):
    run = command([ff, '-nostdin', '-nostats', '-v', 'info', '-threads', '1', '-i', a,
                   '-threads', '1', '-i', b, '-filter_complex', GRAPH,
                   '-map', '[r]', '-map', '[c]', '-f', 'null', '-'])
    rows = re.findall(rb'pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+)', run.stderr)
    old = {(int(i), int(j)): int(d) for i, j, d in rows}
    new = {(i, j): d for i, j, d in pairs}
    return len(old.keys() ^ new.keys()), sum(old[p] != new[p] for p in old.keys() & new.keys())


def run(old, ff, cli, root):
    for matrix in (None, 'smpte170m', 'bt709'):
        a, b = generate(root, matrix)
        results = []
        for x, y in ((a, b), (b, a)):
            report = fixture.match(cli, fixture.OPTIONS['context'], x, y)
            pairs = report['pairs']
            assert pairs and all(i == j for i, j, _ in pairs)
            check_filter(ff, x, y, report)
            original_frames(ff, x, y, pairs)
            results.append(pairs)
        assert results[0] == [[j, i, d] for i, j, d in results[1]]
        print(matrix or 'unspecified', len(results[0]), 'pairs verified both ways')
        if old:
            changed, distances = previous(old, a, b, results[0])
            print('Previous filter differed on', changed, 'pair IDs and', distances, 'shared distances')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ffmpeg', type=Path)
    p.add_argument('--previous-filter', type=Path)
    args = p.parse_args()
    with TemporaryDirectory() as folder:
        run(args.previous_filter.resolve(strict=True) if args.previous_filter else None,
            args.ffmpeg.resolve(strict=True), args.cli.resolve(strict=True), Path(folder))
