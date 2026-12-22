# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify a saved compression sweep. No external libraries or media required."""
import argparse
import json
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(row):
    case = row['case']
    clean = row['kind'] == 'clean'
    if clean:
        stem = f"{row['title']}-{row['start']:03d}-q{row['crf']}-g{row['gop']}"
    else:
        i, k = row['source'], row['donor']
        stem = f"akiyo-000-q23-g12-{row['kind']}-{i:02d}-from-{k:02d}"
        require(abs(i - k) == 1 and 0 <= min(i, k) < max(i, k) < 48, case)
        require(i == 38 or row['kind'] == 'mix-01', case)
    require(case == stem, case)
    require(row['profile'] == 'regional' and row['deliveries'] == 60, case)
    require(all(row[k] is True for k in ('prior_transposed', 'transposed', 'hints_transposed')), case)
    require(all(row[k] == [] for k in ('wrong', 'prior_wrong', 'new_wrong', 'lost')), case)
    require(row['eligible'] == (48 if clean else 47), case)
    require(row['correct'] + row['missed'] == row['eligible'], case)
    require(row['correct'] - row['before'] == row['new_correct'] == len(row['added']), case)

    truth = [4 * n + src for n in range(12) for src in (0, 1, 1, 2, 3)]
    if not clean:
        truth = [None if src == i else src for src in truth]
    for src, slot in row['added'] + row['hints']:
        require(0 <= src < 48 and 0 <= slot < 60, case)
    for axis in (0, 1):
        coords = [x[axis] for x in row['added'] + row['hints']]
        require(len(coords) == len(set(coords)), case)
    require(all(truth[j] == i for i, j in row['added']), case)
    errors = [[i, j] for i, j in row['hints'] if truth[j] != i]
    require(errors == row['hint_wrong'] and row['hint_correct'] + len(errors) == len(row['hints']), case)


def totals(rows):
    return (len(rows), *(sum(r[k] for r in rows) for k in ('eligible', 'before', 'correct')))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('results', type=Path)
    rows = [json.loads(s) for s in p.parse_args().results.read_text().splitlines()]
    require(len(rows) == len({r['case'] for r in rows}) == 130, 'Missing or duplicate case')
    for r in rows:
        verify(r)
    clean = [r for r in rows if r['kind'] == 'clean']
    changed = [r for r in rows if r['kind'] != 'clean']
    expected = {f'{title}-{start:03d}-q{q}-g{gop}' for title in ('akiyo', 'crew')
                for start in (0, 60, 120, 180, 240) for gop in (12, 250)
                for q in ((16, 20, 23, 28) if start == 0 else (23,))}
    require({r['case'] for r in clean} == expected, 'Incomplete clean grid')
    added = {r['case']: r['added'] for r in clean if r['added']}
    require(added == {f'akiyo-000-q{q}-g12': [[38, 48]] for q in (20, 23)}, 'Changed recoveries')
    direct = [r for r in changed if r['source'] == 38]
    require(len(direct) == 24 and all(r['correct'] == 0 for r in direct), 'Direct controls')
    require(sum(r['kind'] == 'mix-01' for r in changed) == 76, 'Isolated blend count')
    require(sum(r['same_file'] for r in changed) == 28, 'File collisions')
    require(totals(clean) == (32, 1536, 558, 560), 'Clean counts')
    require(totals(changed) == (98, 4606, 0, 66), 'Altered counts')
    require(all(r['added'] in ([], [[38, 48]]) for r in changed), 'Other additions')
    require(len({r['source'] for r in changed if r['same_file']}) == 22, 'Affected originals')
    print('Clean', totals(clean), 'Edited', totals(changed), 'Zero wrong or lost')


if __name__ == '__main__':
    main()
