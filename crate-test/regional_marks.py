# SPDX-License-Identifier: LGPL-2.1-or-later
"""Track the 24 distinct-take proposals flagged by the earlier 3x3 activity check."""
import argparse
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from activity_eval import masks
import activity_cases
from beta_cases import eligible
from beta_eval import encode, measure
from regional_verify import comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bridge', 'cli', 'ff', 'candidate', 'probe', 'old'):
        parser.add_argument(name, type=lambda x: Path(x).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode

    assert activity_cases.digest() == Path(activity_cases.__file__).with_suffix('.sha256').read_text().strip()
    total = Counter()
    for spec, video, sound in activity_cases.cases():
        with TemporaryDirectory() as folder:
            root = Path(folder)
            rows = zip('ab', video, sound, spec['crf'], spec['fps'], strict=True)
            paths = [encode(root, *row) for row in rows]
            raw = list(map(decode, paths))
            masks_a, masks_b = (masks(stream, args) for stream in raw)
            arms, _, _ = measure(args, paths, raw, spec['fps'], root/'previous')
            proposals = (arms['assisted'] - arms['released']) & eligible(spec)
            flagged = {(i, j) for i, j in proposals if i in masks_a['grid'] or j in masks_b['grid']}
            for direction in (1, -1):
                data = comparison(args.candidate, paths[::direction], True)
                new = {tuple(row[::direction]) for row in data['regional']['added']}
                assert new <= eligible(spec)
                assert flagged <= new, (spec['scene'], spec['case'], flagged-new)
            total.update(flagged=len(flagged), retained=len(flagged & new))
            if flagged:
                print(spec['scene'], spec['case'], sorted(flagged))
    assert total['flagged'] == total['retained'] == 24, total
    print(dict(total))


if __name__ == '__main__':
    main()
