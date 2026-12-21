# SPDX-License-Identifier: LGPL-2.1-or-later
"""Run the offline blend checks and remove generated frames on exit."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from blend_cases import GROUPS
from blend_report import CONTROLS

HERE = Path(__file__).resolve().parent


def run(*args, output=None):
    if output is None:
        subprocess.run(args, check=True)
    else:
        with output.open('xb') as f:
            subprocess.run(args, stdout=f, check=True)


def main(args, out):
    cache, scores = out/'cache', out/'scores'
    cache.mkdir()
    scores.mkdir()
    for name in ('repeat_scan', 'repeat_patch', 'blend_triplet'):
        source = HERE/f'{name}.rs'
        run('rustc', '--edition', '2021', '-Dwarnings', '-O', source, '-o', out/name)
    probe = out/'blend_triplet'
    run('rustc', '--edition', '2021', '-Dwarnings', '--test', HERE/'blend_triplet.rs',
        '-o', out/'tests')
    run(out/'tests')
    py = (sys.executable, '-B')
    run(*py, HERE/'blend_tests.py')
    for group in GROUPS:
        print('Measuring', group, file=sys.stderr, flush=True)
        run(*py, HERE/'blend_cases.py', args.research_filter, args.cli, args.ff,
            out/'repeat_scan', out/'repeat_patch', cache, group)
        run(*py, HERE/'blend_measure.py', probe, cache, group, output=scores/f'{group}.jsonl')
        if group in CONTROLS:
            run(*py, HERE/'blend_controls.py', args.research_filter, probe, cache, group,
                output=out/f'controls-{group}.jsonl')
    run(*py, HERE/'blend_report.py', args.research_filter, out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    with TemporaryDirectory() as folder:
        main(args, Path(folder))
