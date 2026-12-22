# SPDX-License-Identifier: LGPL-2.1-or-later
"""Separate cadence from compression on the same two public source windows."""
import argparse
import json
from pathlib import Path
import tempfile

import natural
import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('baseline', 'trial', 'out'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(dir=args.out.parent) as scratch:
        root = Path(scratch)
        for name, a, _, truth, _ in natural.cases(root, args.cache, not args.download):
            if not name.endswith('-crf16'):
                continue
            source = natural.pixels(a, 48)
            identity = list(range(48))
            for label, filters, crf, expected in [
                ('self', [], None, identity),
                ('24-lossless', [], 0, identity),
                ('24-lossy', [], 16, identity),
                ('30-lossless', ['-vf', 'fps=30'], 0, truth),
                ('30-lossy', ['-vf', 'fps=30'], 16, truth),
            ]:
                key = name.removesuffix('-crf16') + '-' + label
                b = a
                if crf is not None:
                    b = root / (key + '.mp4')
                    run.controls._ff('-i', a, '-an', '-c:v', 'libx264', '-threads', '1',
                                     *filters, '-crf', str(crf), b)
                if crf == 0 and natural.pixels(b, len(expected)) != [source[i] for i in expected]:
                    raise RuntimeError(f'{key} failed decoded pixel identity')
                row = run.audit(key, a, b, expected, args.baseline.resolve(), args.trial.resolve(), 'file')
                f = row['forward']
                if not row['transposed'] or f['wrong']:
                    raise RuntimeError(f'{key} directional disagreement or wrong pair')
                results.append(row)
                print(key, f['before'], f['correct'], len(f['wrong']), flush=True)
    args.out.write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
