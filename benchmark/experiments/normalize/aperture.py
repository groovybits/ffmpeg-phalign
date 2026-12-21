# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check the 704x480 aperture case across a five-picture MPEG-TS gap."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
import compare
import media as m
import transport as ts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for profile in ('prior', 'candidate'):
        p.add_argument('--'+profile, type=Path, nargs=2, required=True, metavar=('CLI', 'FFMPEG'))
    p.add_argument('--cache', type=Path)
    p.add_argument('--offline', action='store_true')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    root = args.out.resolve().parent
    m.ensure(not args.out.exists(), 'Use a fresh output file')
    table = {}
    for name in ('bus', 'foreman'):
        with TemporaryDirectory(dir=root) as td:
            m.room(root,16*2**30)
            tmp = Path(td)
            src = m.source(bench.BY_ID[name],args.cache,tmp,args.offline,16*2**30).resolve()
            case = next(c for c in ts.CASES if c[0] == 'ntsc_crop')
            paths = [tmp/'a.ts',tmp/'b.ts']
            streams = [ts.encode(src,p,case,bool(k)) for k,p in enumerate(paths)]
            gold = {(i,j) for j,i in enumerate(list(range(ts.START))+list(range(ts.STOP,ts.N)))}
            table[name] = {}
            previous = set()
            for profile in ('prior','candidate'):
                cli, ff = [f.resolve(strict=True) for f in getattr(args,profile)]
                orders = []
                for step in (1,-1):
                    with TemporaryDirectory(dir=tmp) as out:
                        report = ts.audit(cli,ff,True,paths[::step],streams[::step],
                                          {p[::step] for p in gold},Path(out))
                        m.ensure(not any(report['issues'].values()),name+' parity regression')
                        proc = compare._invoke([cli, *compare.FLAGS,'--regional-recovery',*paths[::step]],
                                               allowed=(0,2),env=dict(os.environ,FRAMEALIGN_FFMPEG=str(ff)))
                        data = json.loads(proc.stdout)
                        pairs = {tuple(p[:2][::step]) for p in data['pairs']}
                        m.ensure(report['cli'] == report['filter'] == ts.score(pairs,gold),
                                 name+' measurements disagree')
                        m.ensure(previous <= pairs <= gold,name+' lost or incorrect coordinate')
                        orders.append(pairs)
                        if step == 1:
                            table[name][profile] = dict(**report['cli'],
                                prior_vetoes=data['regional']['prior_vetoes'],
                                additions=sorted(pairs-previous) if profile == 'candidate' else [])
                m.ensure(orders[0] == orders[1], name+' order mismatch')
                previous = orders[0]
    bench.put(args.out,table)


if __name__ == '__main__':
    main()
