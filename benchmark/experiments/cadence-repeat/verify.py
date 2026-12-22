# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check the recorded score totals offline. Run run.py to compare actual pixels."""
import json
from pathlib import Path


def read(name):
    return json.loads((Path(__file__).parent / name).read_text())


def check(rows, expected):
    if len({row['case'] for row in rows}) != expected[0]:
        raise ValueError('Missing or duplicate case')
    for row in rows:
        f = row['forward']
        if not row['transposed'] or f != row['reverse'] or f['wrong']:
            raise ValueError(row['case'])
        if (f['before'] + len(f['added']) != f['correct']
                or f['correct'] + f['missed'] != row['eligible']
                or f['unique_correct'] > row['unique']):
            raise ValueError(row['case'])
    totals = (len(rows), sum(r['eligible'] for r in rows),
              sum(r['forward']['before'] for r in rows),
              sum(r['forward']['correct'] for r in rows))
    if totals != expected:
        raise ValueError(totals)
    print('Cases, eligible originals, previous correct, trial correct', totals)


def main():
    synthetic = read('results.json')
    check([r for r in synthetic if r['profile'] == 'file'], (21, 825, 663, 730))
    targets = [r for r in synthetic if r['case'] == 'target']
    if {r['profile'] for r in targets} != {'file', 'enhanced', 'regional'}:
        raise ValueError('Expected three recovery profiles')
    for row in targets:
        check([row], (1, 48, 36, 48))
        if row['forward']['added'] != [[4*i+1, 5*i+1] for i in range(12)]:
            raise ValueError('Repeat phase changed')
    real = read('natural/result.json')
    check([r for r in real if 'blend' not in r['case']], (4, 192, 63, 64))
    check([r for r in real if 'blend' in r['case']], (1, 36, 35, 35))
    isolate = read('natural/isolation.json')
    for name, scores in [('crew', [(48, 48), (48, 48), (48, 48), (36, 38), (36, 37)]),
                         ('akiyo', [(48, 48), (48, 48), (38, 38), (33, 33), (0, 0)])]:
        for label, (before, correct) in zip(
                ['self', '24-lossless', '24-lossy', '30-lossless', '30-lossy'], scores):
            check([r for r in isolate if r['case'] == name + '-' + label], (1, 48, before, correct))
    for name, n in [('base', 36), ('trial', 47)]:
        for side in ('forward', 'reverse'):
            r = read('browser/evidence.json')[name]['directions'][side]
            if (r['matches'], r['wrong'], r['lost']) != (n, 0, 0):
                raise ValueError('Browser score changed')
    checks = read('browser/controls-evidence.json')
    if len(checks) != 26 or any(r['addedWrong'] or r['lost'] or r['baseWrong'] for r in checks):
        raise ValueError('Unexpected control evidence')
    print('Browser snapshot and captured controls passed')


if __name__ == '__main__':
    main()
