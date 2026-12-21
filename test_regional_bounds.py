# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check regional input boundaries with temporary FFV1 clips.

Run python3 test_regional_bounds.py /path/to/patched/ffmpeg /path/to/framealign
with a general-purpose ffmpeg and ffprobe on PATH. Disable automatic filter
conversion to test the original sample format and range. Otherwise FFmpeg can
convert unsupported video before the matching filter sees it.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


COUNT = 12
PAIR = re.compile(r'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                  r'reference_pts=(-?\d+) candidate_pts=(-?\d+) steps=(\d+),(\d+),(\d+)')


def run(args):
    return subprocess.run(args, capture_output=True, text=True, timeout=30)


def clip(root, name, size='96x64', fmt='yuv420p', level='tv', duplicate_pts=False):
    path = root / (name + '.mkv')
    filters = f'scale=out_range={level},format={fmt},setparams=range={level}'
    if duplicate_pts:
        filters += ',setpts=floor(N/2)'
    out = run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'lavfi', '-i',
               f'testsrc=size={size}:rate=24', '-filter_threads', '1', '-vf', filters,
               '-frames:v', str(COUNT), '-fps_mode', 'passthrough', '-c:v', 'ffv1',
               '-color_range', level, '-threads', '1', path])
    assert out.returncode == 0, out.stderr
    info = run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                'stream=width,height,pix_fmt,color_range,time_base:frame=pts', '-of', 'json', path])
    assert info.returncode == 0, info.stderr
    data = json.loads(info.stdout)
    stream, = data['streams']
    assert f"{stream['width']}x{stream['height']}" == size, stream
    assert (stream['pix_fmt'], stream['color_range'], stream['time_base']) == (fmt, level, '1/1000'), stream
    pts = [frame['pts'] for frame in data['frames']]
    assert len(pts) == COUNT and len(set(pts)) == (COUNT // 2 if duplicate_pts else COUNT), pts
    return path, pts


def compare(tools, a, b, clock=False, reject=None):
    mode = 'shared_clock' if clock else 'picture'
    flag = '--regional-clock' if clock else '--regional-recovery'
    graph = f'[0:v][1:v]framealign=regional_recovery={2 if clock else 1}:trace_gaps=1[a][b]'
    case = (a[0].name, b[0].name, mode)
    cli = run([tools.framealign, flag, '--trace-gaps', a[0], b[0]])
    ff = run([tools.ffmpeg, '-hide_banner', '-nostdin', '-nostats', '-xerror',
              '-noauto_conversion_filters', '-filter_complex_threads', '1',
              '-threads', '1', '-i', a[0], '-threads', '1', '-i', b[0],
              '-filter_complex', graph, '-map', '[a]', '-map', '[b]',
              '-threads', '1', '-f', 'framecrc', '-'])
    packets = [row.split(',') for row in ff.stdout.splitlines() if row and not row.startswith('#')]
    if reject:
        cli_reason, ff_reason = reject
        assert cli.returncode == 1 and re.search(cli_reason, cli.stderr), (case, cli.stderr[-800:])
        assert ff.returncode > 0 and re.search(ff_reason, ff.stderr), (case, ff.stderr[-800:])
        assert not cli.stdout.strip() and not packets and not re.search(r'\bpair=\d+', ff.stderr), case
        return

    assert cli.returncode == 0, (case, cli.stderr[-800:])
    assert ff.returncode == 0, (case, ff.stderr[-800:])
    report = json.loads(cli.stdout)
    assert report['regional']['mode'] == mode and not report['regional']['added'], case
    assert re.search(r'regional_added=0 .*mode=' + mode + r'\b', ff.stderr), case
    assert report['pairs'] == [[i, i, 0] for i in range(COUNT)], case
    assert report['left_timing']['pts_us'] == [t * 1000 for t in a[1]], case
    assert report['right_timing']['pts_us'] == [t * 1000 for t in b[1]], case
    rows = [list(map(int, row)) for row in PAIR.findall(ff.stderr)]
    expected = [[i, *pair, a[1][i], b[1][i], *report['matched_steps'][i]]
                for i, pair in enumerate(report['pairs'])]
    assert rows == expected, (case, rows)
    left, right = ([p[1:] for p in packets if int(p[0]) == side] for side in (0, 1))
    assert len(left) == COUNT and left == right, case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ffmpeg', help='FFmpeg with the framealign filter')
    parser.add_argument('framealign', help='Rust CLI with regional recovery')
    tools = parser.parse_args()
    if not __debug__:
        parser.error('Run without Python optimization so assertions are enabled')
    with TemporaryDirectory() as directory:
        root = Path(directory)
        normal = clip(root, 'limited')
        minimum = clip(root, 'minimum', '32x32')
        partial = clip(root, 'odd_chroma', '94x62')
        for source in (normal, minimum, partial):
            for clock in (False, True):
                compare(tools, source, source, clock=clock)

        limited = 'limited-range yuv420p'
        conversion = 'common format|automatic conversion is disabled'
        geometry = 'equal even sizes'
        full = clip(root, 'full', level='pc')
        deep = clip(root, 'ten_bit', fmt='yuv420p10le')
        small = clip(root, 'below_minimum', '30x64')
        duplicate = clip(root, 'duplicate_pts', duplicate_pts=True)
        compare(tools, full, full, reject=(limited, limited))
        compare(tools, small, small, reject=(limited, geometry))
        for other, reason in (
            (full, (limited, limited + '|' + conversion)),
            (deep, (limited, conversion)),
            (partial, ('equal picture sizes', geometry)),
            (duplicate, ('failed decoding|increasing|timestamps', 'geometry and timestamps')),
        ):
            compare(tools, normal, other, reject=reason)
            compare(tools, other, normal, reject=reason)
    print('Regional bounds passed (6 identity comparisons, 10 rejections without output)')


if __name__ == '__main__':
    main()
