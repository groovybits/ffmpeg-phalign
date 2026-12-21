# SPDX-License-Identifier: LGPL-2.1-or-later
"""Revisit both locked-pair ledgers with the actual candidate CLI and FFmpeg."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

SPLICE = Path(__file__).resolve().parents[1] / 'splice'
sys.path.insert(0, str(SPLICE))
import audit
import challenge
from audit import bench, ensure, m


def delta(old, row):
    name = row['name']
    ensure(all(row[k] == old[k] for k in ('name','eligible','streams','regional')),
           name+' fixture or additions changed')
    before, after = [set(map(tuple, r['accepted'])) for r in (old,row)]
    other = set(map(tuple, old['existing_other']))
    ensure(after <= before, name+' new pair')
    ensure((before-after) <= other and old['correct'] == row['correct'], name+' lost good pair')
    ensure(other & after == set(map(tuple,row['existing_other'])), name+' different wrong pairs')
    return sorted(before-after)


def pinned():
    for filename, specs in [('audit',audit.cases()), ('challenge',challenge.cases())]:
        data = json.loads((SPLICE/(filename+'.json')).read_text())
        ensure(data['scope'] == 'CLI and FFmpeg in both orders', 'Missing paired audit')
        yield from zip(specs, data['cases'], strict=True)


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build', nargs=2, type=Path, required=True, metavar=('CLI','FFMPEG'))
    ap.add_argument('--cache', type=Path)
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', type=Path, required=True)
    return ap


def main():
    args = parser().parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    build = [f.resolve(strict=True) for f in args.build]
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        for spec,old in sorted(pinned(), key=lambda entry: not entry[1]['existing_other']):
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as td:
                tmp = Path(td)
                src = m.source(bench.BY_ID[spec[0]], args.cache, tmp, args.offline, floor)
                row = audit.audit(tmp,build,src.resolve(),spec)
            row['removed'] = delta(old, row)
            print(json.dumps(row, separators=(',',':')), flush=True)
            rows.append(row)
    bench.put(args.out, dict(scope='CLI and FFmpeg in both orders', cases=rows))


if __name__ == '__main__':
    main()
