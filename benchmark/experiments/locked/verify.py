# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reconcile stored CLI/filter ledgers against the prior maps without decoding."""
import argparse
import json
from pathlib import Path

from check import delta, ensure, pinned
import graphics


def read(root, file):
    report = json.loads((root/file).read_text())
    ensure(report['scope'] == 'CLI and FFmpeg in both orders', 'Missing two-way audit')
    return report['cases']


def score(label, cases):
    correct = eligible = removed = other = 0
    for old, row, diff in cases:
        ensure(delta(old,row) == list(map(tuple,diff)), 'Unrecorded change')
        for item in [old,row]:
            pairs = set(map(tuple,item['accepted']))
            wrong = set(map(tuple,item['existing_other']))
            ensure(len(pairs) == len(item['accepted']) and wrong <= pairs
                   and len(pairs-wrong) == item['correct'] <= item['eligible']
                   and set(map(tuple,item['regional'])) <= pairs, 'Map totals differ')
        correct += row['correct']
        eligible += row['eligible']
        removed += len(diff)
        other += len(row['existing_other'])
    print(label, len(cases), 'cases', correct, '/', eligible, 'correct',
          eligible-correct, 'missed', other+removed, '->', other,
          'wrong', 'lost 0, added 0')


def main(root):
    old = {row['name']:row for spec,row in pinned()}
    rows = read(root,'audit.json')
    ensure(len(old) == len(rows) and set(old)=={r['name'] for r in rows}, 'Incomplete retest')
    for title in ('bus','crew'):
        score(title, [(old[r['name']],r,r['removed']) for r in rows if r['name'].startswith(title+'.')])
    stats = json.loads((root/'quality.json').read_text())
    ensure(stats['metrics'] == ['PSNR','SSIM','VMAF NEG'], 'Different metrics')
    expected = {r['name']:r['correct'] for r in rows if r['name'].startswith('bus.')
                and r['name'].endswith('.0.default') and old[r['name']]['existing_other']}
    ensure(len(expected)==len(stats['cases'])==3 and
           expected=={q['name']:q['verified_pairs'] for q in stats['cases'] if q['withheld']==[20,20]},
           'Quality controls differ')
    fresh = read(root, 'graphics.json')
    for spec, data in zip(graphics.cases(),fresh,strict=True):
        title,start,h,mark,mode = spec
        ensure(data['current']['name']==f'{title}-{start}-{mark}.{h}.{mode}.0.default',
               'Different graphics test')
    for title in ('crew','akiyo'):
        score(title+' graphics', [(r['prior'],r['current'],r['removed']) for r in fresh
                                   if r['current']['name'].startswith(title+'-')])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results',nargs='?',type=Path,default=Path(__file__).resolve().parent)
    main(ap.parse_args().results)
