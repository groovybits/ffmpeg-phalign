# Copyright (c) 2026 Christi Kennedy
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare every VMAF observation with tracing off and on after a 112-frame insert."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import subprocess

from suite_fixtures import FLAGS, encode, fresh, run


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ff', type=Path)
    p.add_argument('directory', type=Path, help='new folder for generated inputs and reports')
    args = p.parse_args()
    if not __debug__:
        p.error('Enable assertions')
    folder = args.directory.resolve()
    folder.mkdir()
    _, _, q, a, b, _, _ = next(item for item in fresh() if item[:3] == ('cuts', 'insert', 37))
    paths = [folder/'reference.mkv', folder/'delivery.mkv']
    for path, frames, crf in zip(paths, [a, b], [22, q]):
        encode(path, frames, crf, Fraction(30000, 1001))
    cli = [args.cli.resolve(), *FLAGS, '--guard-chroma', '--guard-replays', '--trace-gaps']
    data = json.loads(run([*cli, *paths]).stdout)
    (folder/'alignment.json').write_text(json.dumps(data, indent=2)+'\n')
    hints = data['gap_hints']['rows']
    pairs = data['pairs']
    assert hints and pairs and data['gap_hints']['scored'] is False
    assert all(i+112 == j for i, j, *_ in hints+pairs)
    assert len({i for i, *_ in hints+pairs}) == len(hints)+len(pairs)
    results = []
    for enabled in [0, 1]:
        name = 'trace' if enabled else 'control'
        graph = ('[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1:'
                 f'guard_chroma=1:guard_replays=1:trace_gaps={enabled}[r][c];'
                 '[c][r]libvmaf=model=version=vmaf_v0.6.1:n_threads=1:'
                 f'log_fmt=json:log_path={name}.json[out]')
        cmd = [args.ff.resolve(), '-nostdin', '-nostats', '-xerror', '-v', 'info',
               '-i', paths[0], '-i', paths[1], '-filter_complex', graph,
               '-map', '[out]', '-f', 'null', '-']
        out = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, timeout=60)
        if out.returncode:
            raise RuntimeError(out.stderr[-600:])
        def indices(marker):
            pattern = marker + r' reference=(\d+) candidate=(\d+) distance=(\d+)'
            return [list(map(int, r)) for r in re.findall(pattern, out.stderr)]
        assert indices(r'pair=\d+') == pairs
        assert indices('gap_hint') == [v[:3] for v in hints]*enabled
        result = json.loads((folder/(name+'.json')).read_text())
        assert len(result['frames']) == len(pairs)
        results.append(result)
    assert results[0]['frames'] == results[1]['frames']
    assert results[0]['pooled_metrics'] == results[1]['pooled_metrics']
    print(len(pairs), 'scored,', len(hints), 'unscored hints,',
          'identical per-frame VMAF and pooled metrics with tracing off and on.')


if __name__ == '__main__':
    main()
