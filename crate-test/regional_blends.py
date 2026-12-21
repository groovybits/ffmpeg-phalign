# SPDX-License-Identifier: LGPL-2.1-or-later
"""Stress the regional pass with long and short runs of forward blends."""
from collections import Counter
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import beta_cases
import regional_verify as verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('bridge', 'baseline', 'cli', 'ff'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--previous-regional', type=lambda p: Path(p).resolve(strict=True),
                        help='Also require all positions and distances from this earlier regional CLI')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    args.file_recovery = False
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode

    beta_cases.verify()
    totals = {k: Counter() for k in ('released', 'picture', 'assisted', 'clock')}
    count = 0
    for spec, video, sound in beta_cases.cases():
        if spec['case'] != 'intact':
            continue
        for weight in (5, 15, 25):
            for start, end in ((12, 76), (30, 37)):
                target = video[1].copy()
                source = target.astype('i4')
                blend = (source[start:end] * (100 - weight)
                         + source[start + 1:end + 1] * weight + 50) // 100
                target[start:end] = blend.astype('u1')
                assert all((target[i] != source[i]).any() for i in range(start, end))
                label = f'{weight}pct-{start}-{end}'
                truth = dict(spec, case=label, altered=list(range(start, end)))
                with TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    inputs = zip('ab', (video[0], target), sound, spec['crf'], spec['fps'], strict=True)
                    paths = [verify.encode(root, *values) for values in inputs]
                    result = verify.evaluate(args, truth, paths, list(map(decode, paths)), root)
                for key, row in result.items():
                    totals[key].update(row)
                count += 1
                print(spec['scene'], label, result['assisted'], flush=True)
    assert count == 12
    print(json.dumps(totals, sort_keys=True))


if __name__ == '__main__':
    main()
