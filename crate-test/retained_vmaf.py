# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check that downstream VMAF consumes exactly the final pair list."""
import argparse
import json
import os
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cadence_cases
from cadence_verify import encode
from regional_verify import comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bridge', 'base_cli', 'base_ff', 'cli', 'ff'):
        parser.add_argument(name, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('--initial', action='store_true',
                        help='Compare the initial-pass hold and local controls')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.bridge))
    cadence_cases.verify()
    totals = {}
    graph = ('[0:v][1:v][0:a][1:a]avalign=regional_recovery=1[r][c][u][v];'
             '[u]anullsink;[v]anullsink;'
             '[c][r]libvmaf=n_threads=1:log_fmt=json:log_path=quality.json[out]')
    for spec, video, sound in cadence_cases.cases():
        if spec['case'] not in (('hold', 'local') if args.initial else ('splice',)):
            continue
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = [encode(root, *row) for row in
                     zip('ab', video, sound, spec['pts_ms'], spec['crf'], strict=True)]
            results = {}
            for label, cli, ff in (('before', args.base_cli, args.base_ff), ('after', args.cli, args.ff)):
                os.environ['FRAMEALIGN_FFMPEG'] = str(ff)
                pairs = comparison(cli, paths, True)['pairs']
                cmd = [ff, '-nostdin', '-v', 'error', '-xerror', '-i', paths[0], '-i', paths[1],
                       '-filter_complex', graph, '-map', '[out]', '-f', 'null', '-']
                with TemporaryDirectory(dir=root) as d:
                    subprocess.run(cmd, cwd=d, check=True, timeout=90)
                    rows = json.loads((Path(d)/'quality.json').read_text())['frames']
                assert [r['frameNum'] for r in rows] == list(range(len(pairs)))
                results[label] = len(rows)
            label = spec['scene'] + '-' + spec['case'] if args.initial else spec['scene']
            totals[label] = results
    assert len(totals) == (4 if args.initial else 2)
    print(json.dumps(totals, sort_keys=True))


if __name__ == '__main__':
    main()
