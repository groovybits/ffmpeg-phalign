# Copyright (c) 2026 Christi Kennedy
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check FFmpeg's standalone profile against the unmodified CLI defaults."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from test_bridge import clip, fixtures, video


def compare(ff, cli, left, right):
    ref = subprocess.run([cli, left, right], capture_output=True, timeout=30)
    assert ref.returncode in (0, 2), ref.stderr[-500:]
    report = json.loads(ref.stdout)
    assert (ref.returncode == 2) == (report['matched_count'] == 0)
    base = [ff, '-hide_banner', '-nostdin', '-nostats', '-xerror',
            '-i', left, '-i', right, '-filter_complex']
    graph = '[0:v][1:v]framealign=cli_defaults=1'
    outputs = ['-map', '[a]', '-map', '[b]', '-f', 'null', '-']
    run = subprocess.run([*base, graph + '[a][b]', *outputs],
                         capture_output=True, check=True, timeout=30)
    pattern = rb'pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+) '
    pairs = [list(map(int, row)) for row in re.findall(pattern, run.stderr)]
    assert pairs == report['pairs']
    assert int(re.findall(rb'frame=\s*(\d+)', run.stderr)[-1]) == len(pairs)
    if left.name == 'insert_24-a.mkv':
        for conflict in ('file_recovery', 'regional_recovery', 'trace_gaps', 'scenes'):
            reject = subprocess.run([*base, graph + ':' + conflict + '=1[a][b]', *outputs],
                                    capture_output=True, timeout=30)
            assert reject.returncode and b'cli_defaults requires standalone' in reject.stderr
    return pairs


def main(ff, cli, root):
    pictures = list(clip(120, 1)) + list(clip(120, 13))
    for name, left, right, ar, br, lossy in fixtures():
        if name not in ('insert_24', 'drop_60_30', 'unrelated'):
            continue
        a, b = root / (name + '-a.mkv'), root / (name + '-b.mkv')
        video(a, [pictures[i] for i in left], ar)
        video(b, [pictures[i] for i in right], br, lossy)
        pairs = compare(ff, cli, a, b)
        assert pairs == [[j, i, d] for i, j, d in compare(ff, cli, b, a)]
        assert all(left[i] == right[j] for i, j, _ in pairs)
        assert bool(pairs) == (name != 'unrelated')
        print(name, len(pairs), 'pairs in each direction')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit('Usage: python3 test_cli_defaults.py /path/to/ffmpeg /path/to/framealign')
    with tempfile.TemporaryDirectory() as folder:
        main(*[Path(p).resolve(strict=True) for p in sys.argv[1:]], Path(folder))
