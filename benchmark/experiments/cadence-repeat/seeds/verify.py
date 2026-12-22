# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check saved rows offline without decoding media. Use run_seed.py for a full replay."""
import argparse
import json
from pathlib import Path

EXPECTED = {
    # cases, eligible originals, previous correct, new correct, eligible hints, ineligible hints
    'opening': (5, 228, 104, 107, 83, 0),
    'additional': (13, 323, 41, 47, 207, 293),
    'edits': (14, 473, 0, 13, 215, 83),
    'planes': (46, 2178, 0, 113, 1911, 46),
    'isolated': (76, 3572, 0, 213, 3134, 73),
    'generated': (21, 825, 730, 730, 1, 0),
}


def verify(rows, expected):
    names = set()
    for r in rows:
        names.add(r['case'])
        if (r['prior_wrong'] or r['wrong'] or r['lost'] or r['new_wrong']
                or not all(r[k] for k in ('prior_transposed', 'transposed', 'hints_transposed'))
                or r['before'] + r['new_correct'] != r['correct']
                or len(r['added']) != r['new_correct']
                or r['correct'] + r['missed'] != r['eligible']
                or len(r['hints']) != r['hint_correct'] + len(r['hint_wrong'])
                or any(item not in r['hints'] for item in r['hint_wrong'])):
            raise ValueError(r['case'])
        for k in [0, 1]:
            positions = [p[k] for p in r['hints'] + r['added']]
            if len(positions) != len(set(positions)):
                raise ValueError('Overlapping positions in ' + r['case'])
    totals = (len(names), *(sum(r[k] for r in rows) for k in
              ('eligible', 'before', 'correct', 'hint_correct')), sum(len(r['hint_wrong']) for r in rows))
    if totals != expected or len(names) != len(rows):
        raise ValueError((totals, expected))
    print(totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=Path(__file__).parent / 'results')
    folder = parser.parse_args().folder
    cases = {}
    for group, counts in EXPECTED.items():
        rows = [json.loads(line) for line in (folder / (group + '.jsonl')).read_text().splitlines()]
        verify(rows, counts)
        cases[group] = rows
    clean = [r for r in cases['opening'] if 'crf' in r['case']]
    clean.extend(r for r in cases['additional'] if r['case'].endswith('-clean'))
    verify(clean, (9, 432, 109, 118, 215, 0))
    target = next(r for r in clean if r['case'] == 'akiyo-crf16')
    if target['added'] != [[18, 23], [26, 33], [36, 45]] or len(target['hints']) != 42:
        raise ValueError('Unexpected opening Akiyo results')
    for key, count, identities in [('same_file', 14, 14), ('same_pixels', 14, 14),
                                   ('same_thumbnails', 22, 20)]:
        subset = [r for r in cases['isolated'] if r[key]]
        if len(subset) != count or len({r['source'] for r in subset}) != identities:
            raise ValueError(key)
    print('Verified 175 comparisons, including nine clean public-source encodes.')


if __name__ == '__main__':
    main()
