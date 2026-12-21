# SPDX-License-Identifier: LGPL-2.1-or-later
"""Run the same probe at known source times, including times outside either map."""
import argparse
import json
from pathlib import Path
import sys

from blend_cases import cases, read
from blend_measure import measure


def reference(group):
    return 'joint' if group == 'curve' else 'clean'


def selected(group, label):
    return group != 'curve' or label in ('joint', 'blend5', 'blend25', 'dissolve',
                                         'luma_mark', 'chroma_mark')


def observations(probe, cache, group):
    for (row, data), trial in zip(read(cache/group), cases(group), strict=True):
        label, q, _, _, path, _, _, edited, *_ = trial
        assert label == row['case'] and q == row['crf']
        if not selected(group, label):
            continue
        assert None not in path and len(set(path)) == len(path)
        if label == reference(group):
            assert not edited
            clean_path = path
        assert clean_path == path
        pairs = [[i, j, 'modified' if j in edited else 'unique'] for j, i in enumerate(path)]
        known = dict(row, pairs={'extra': pairs, 'rust': []})
        result = measure(probe, known, data)
        yield dict(group=group, case=label, crf=q, observations=result['observations'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'probe', 'cache'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=('curve', 'test', 'confirm', 'last', 'validation'))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    for item in observations(args.probe, args.cache, args.group):
        print(json.dumps(item), flush=True)
