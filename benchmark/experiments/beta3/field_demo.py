# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exercise the CLI, both framealign outputs and VMAF on two field examples."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import math
import sys
import subprocess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replay import bench, compare, m, ensure


def check(build, cache, floor):
    cli, ff = [(build/tool).resolve(strict=True) for tool in ('framealign', 'ffmpeg')]
    for name, case, expected in (('akiyo', 'tff_wrong', 0), ('crew', 'bff_bwdif', 117)):
        row = bench.BY_ID[name]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            m.room(folder, floor)
            source = m.source(row, cache, folder, True, floor)
            ref = m.decode(source, m.N, True)
            export = folder/'fixture'
            bench.run_case(row, case, ref, None, source, folder, {}, export)
            truth = json.loads((export/'truth.json').read_text())['lineage']
            paths = [export/'a.mkv', export/'b.mkv']
            raw = [ref, m.decode(paths[1], m.N)]
            coords = None
            for step in (1, -1):
                inputs = paths[::step]
                pairs = compare.run(cli, ff, 'regional', inputs, raw[::step], folder)
                pairs = [p[::step] for p in pairs]
                ensure(len(pairs) == expected and all(truth[j] == [i] for i, j in pairs),
                       'Unexpected pair count or field time')
                ensure(coords is None or pairs == coords, 'Order changed')
                coords = pairs
                if not pairs:
                    print(name, case, step, 'no scored pairs, VMAF skipped')
                    continue
                # Use the delivered picture as the distorted input in either direction.
                order = '[b][a]' if step == 1 else '[a][b]'
                log = folder/f'metric{step}.json'
                graph = (f'[0:v][1:v]framealign={compare.OPTIONS}:regional_recovery=1[a][b];'
                         f'{order}libvmaf=log_fmt=json:log_path=metric{step}.json:n_threads=1[q]')
                cmd = [ff, '-nostdin', '-v', 'error', '-xerror', '-filter_complex_threads', '1']
                for path in inputs:
                    cmd += ['-threads', '1', '-protocol_whitelist', 'file,pipe', '-i', path]
                cmd += ['-filter_complex', graph, '-map', '[q]', '-f', 'null', '-']
                subprocess.run(cmd, cwd=folder, check=True, timeout=120)
                scores = [f['metrics']['vmaf'] for f in json.loads(log.read_text())['frames']]
                ensure(len(scores) == expected and all(map(math.isfinite, scores)), 'VMAF output')
                if step == 1:
                    forward = scores
                else:
                    ensure(scores == forward, 'VMAF changed with order')
                print(name, case, step, len(scores), 'matched frames, mean VMAF',
                      round(sum(scores)/len(scores), 3))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    ensure(args.floor_gib >= 0, 'Invalid disk floor')
    check(args.build, args.cache, args.floor_gib * 2**30)
