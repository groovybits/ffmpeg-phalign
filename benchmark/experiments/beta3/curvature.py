# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check that the correction preserves every frozen v45 trace in both orders."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import tiles
from tiles import blends, bench, ensure, m, read


def compare(rows, before, data):
    ensure(data['v45_sha256']==m.sha(HERE/'v45.json'), 'Wrong v45 baseline')
    totals = blends.verify(rows,before,data['cases'])
    ensure(totals==data['totals'], 'Totals drift')
    ensure(all(v['sha256']==before[k]['sha256'] for k,v in data['cases'].items()),
           'A fixed trace changed')
    for group in ('evaluation','development'):
        print(group,dict(totals[group]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path)
    parser.add_argument('--save',action='store_true')
    args = parser.parse_args()
    if args.save and not args.run:
        parser.error('--save requires an actual replay')
    path = HERE/'v46.json'
    rows,v44 = tiles.baseline()
    old = read(HERE/'v45.json')
    tiles.verify(rows,v44,old)
    baseline = old['cases']
    if args.run:
        actual = blends.collect(args.run,rows)
        actual['v45_sha256'] = m.sha(HERE/'v45.json')
        actual['totals'] = blends.verify(rows,baseline,actual['cases'])
        compare(rows,baseline,actual)
        if args.save:
            bench.put(path,actual)
    compare(rows,baseline,read(path))
    print('Verified all 397 v46 traces against v45.')


if __name__=='__main__':
    main()
