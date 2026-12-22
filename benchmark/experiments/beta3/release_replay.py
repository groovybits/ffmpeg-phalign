# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replay only the 386 in-scope comparisons from the verified local cache."""
import argparse
from pathlib import Path
import platform
import shutil
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replay import GROUPS, ROOT, batch, bench, ensure, m

all_recipes = bench.recipes


def cases(row):
    names = [c for c in all_recipes(row) if c != 'weak_mix']
    return sorted(names, key=lambda c: not c.endswith('_wrong'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('cache', 'build', 'out'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--split', choices=('development', 'evaluation'))
    p.add_argument('--source', choices=[r['id'] for r in bench.SOURCES if r['split'] != 'reserve'])
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    ensure(args.floor_gib >= 0, 'Invalid floor')
    args.out = args.out.resolve()
    args.out.mkdir(exist_ok=True)
    tools = {'regional': [(args.build/k).resolve(strict=True) for k in ('framealign', 'ffmpeg')]}
    files = [ROOT/'sources.json', *ROOT.glob('*.py'), HERE/'replay.py', Path(__file__)]
    metadata = dict(version=1, python=platform.python_version(), numpy=bench.np.__version__,
                    files={f.name: m.sha(f) for f in files},
                    encoders=[bench.fingerprint(Path(shutil.which(x))) for x in ('ffmpeg','ffprobe')],
                    matchers={'regional': list(map(bench.fingerprint, tools['regional']))})
    with patch.object(bench, 'recipes', cases):
        for track, split, folder in GROUPS:
            if args.split and split != args.split:
                continue
            rows = [r for r in bench.SOURCES if r['track']==track and r['split']==split]
            batch(args, tools, args.out/folder, rows, metadata)
    ensure(metadata['matchers']['regional'] == list(map(bench.fingerprint, tools['regional'])),
           'Build changed')


if __name__ == '__main__':
    main()
