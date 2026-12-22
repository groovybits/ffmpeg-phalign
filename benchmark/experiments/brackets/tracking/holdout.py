# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paired, offline ticker controls. Run with --before, --after, --cache and --out.
Audit the saved comparison with holdout.py --check holdout.jsonl.
"""
from collections import Counter
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2])]
from verify import GOLD, check, coords, read

# Crew and Bus use shifted starts but overlap earlier footage. Bus has 150 frames.
# Foreman is separate from the development titles for this ticker experiment.
WINDOWS = {'crew': 218, 'bus': 49, 'foreman': 177}
POSITIONS = (5, 9, 16, 28, 36, 43)
LENGTHS = (9, 18)


def audit(path):
    rows = read(path)
    index = {(r['title'], r['profile'], r['dose']): r for r in rows}
    expected = {(t, f'g{g}', d) for t in WINDOWS for g in LENGTHS for d in (0, -1, 1)}
    check(len(index) == len(rows) and set(index) == expected, 'Incomplete or duplicate holdout')
    scores = {t: Counter() for t in WINDOWS}
    for (title, profile, dose), row in index.items():
        edits = {p for p in GOLD if dose and p[0] in POSITIONS}
        check(row['start'] == WINDOWS[title] and row['edits'] == sorted(map(list, edits)),
              'Changed window or edit')
        keys = list(range(0, 43, int(profile[1:])))
        types = row['types']
        check(row['keys'] == keys and len(types) == 43 and set(types) <= set('IPB')
              and all(types[k] == 'I' for k in keys), 'Changed GOP')
        check(len(row['streams']) == 2 and all(re.fullmatch('[a-f0-9]{64}', h)
              for h in (row['raw'], *row['streams'])), 'Bad input digest')
        check(row['raw'] == index[title, 'g9', dose]['raw'] and
              row['streams'][0] == index[title, 'g9', 0]['streams'][0], 'Changed samples')
        before, after = (coords(row[k]) for k in ('before', 'after'))
        for key, pairs in [('before', before), ('after', after), ('wrong', after & edits)]:
            check(row[key] == sorted(map(list, pairs)), 'Duplicate or mislabeled coordinate')
        check(before - edits <= after <= before <= GOLD, 'Lost good pair or new acceptance')
        clean = coords(index[title, profile, 0]['before'])
        scores[title].update(cases=1, eligible=len(GOLD-edits), correct=len(after-edits),
                             mixed=len(edits), accepted_clean=len(edits & clean),
                             old_wrong=len(before & edits), wrong=len(after & edits))
    for title, score in scores.items():
        print(title, dict(score))
    return scores


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--check':
        audit(Path(sys.argv[2]))
    else:
        # The same driver as the earlier windows runs both builds in both orders.
        import extra
        extra.__doc__ = __doc__
        extra.WINDOWS = WINDOWS
        extra.POSITIONS = POSITIONS
        extra.LENGTHS = LENGTHS
        extra.main()
