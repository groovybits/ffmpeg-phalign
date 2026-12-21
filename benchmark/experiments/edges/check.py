# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check wider edge fits and the frames on both sides of a deletion."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
import compare
from experiments.geometry import check as geometry
import media as m
from media import ensure
import score
import transport as ts


def matrix(group):
    if group == 'original':
        for label, modes in {
            'bus': ('clean','mix1','mix2','mix4','mix12','cycle2','hold',
                    'single.14.1.1','single.17.-1.1','single.45.1.1'),
            'foreman': ('clean','mix1'), 'mobile': ('clean','cycle4'), 'crew': ('clean',)
        }.items():
            for mode in modes:
                yield label, 480, mode, 0, None
        for mode in ('clean','single.13.-1.3'):
            yield 'bus', 576, mode, 0, None
    elif group == 'boundaries':
        # Previous/next on the long deck, then the other side of the splice.
        for height in (480,576):
            for weight in (1,2,4):
                for i in (20,26):
                    for offset in (-1,1,6 if i==20 else -6):
                        yield 'bus', height, f'single.{i}.{offset}.{weight}', 0, None
    elif group == 'interiors':
        for i in (1,2,3,4,5,6,8,9,10,*range(12,20),*range(33,44),45,46):
            for offset in (-1,1):
                yield 'bus', 480, f'single.{i}.{offset}.1', 0, None
    elif group == 'scalers':
        # 48 later pictures from each source, disjoint from the first window.
        for label in ('bus','foreman','crew','mobile'):
            for kernel in ('bilinear','lanczos'):
                for mode in ('clean','mix1'):
                    yield label, 480, mode, 72, kernel
    elif group == 'regressions':
        yield 'bus', 480, 'single.46.1.1', 0, None
        yield 'bus', 576, 'single.26.-1.1', 0, None
        for height in (480,576):
            for mode in ('single.20.1.1','single.20.6.4','single.26.-6.1'):
                yield 'bus', height, mode, 0, None


def window(src, dst, start):
    if not start:
        return src
    with src.open('rb') as inp, dst.open('xb') as out:
        out.write(inp.readline())
        size = 352*288*3//2
        for k in range(start+ts.N):
            ensure(inp.readline().startswith(b'FRAME'), 'Bad CIF header')
            data = inp.read(size)
            ensure(len(data) == size, 'Short CIF input')
            if k >= start:
                out.write(b'FRAME\n'+data)
    return dst


def forward(root, build, paths, streams, gold):
    cli, ff = build
    p = compare._invoke([cli,*compare.FLAGS,'--regional-recovery',*paths],
                        allowed=(0,2),env=dict(os.environ,FRAMEALIGN_FFMPEG=str(ff)))
    data = json.loads(p.stdout)
    pairs = {(i,j) for i,j,_ in data['pairs']}
    blocked = {(i,j):k for i,j,_,k in data['possible_mixtures']}
    ensure(len(pairs)==len(data['pairs']) and not pairs.intersection(blocked), 'Invalid map')
    return pairs, blocked, data['regional']['prior_vetoes']


def run(root, builds, source, spec, audit):
    label, height, mode, start, kernel = spec
    name = f'{label}.{height}.{mode}.{start}.{kernel or "default"}'
    case = ts.CASES[2] if height == 480 else ('pal_crop',576,704,704,'16:9')
    with TemporaryDirectory(dir=root) as td:
        tmp = Path(td)
        src = window(source, tmp/'window.y4m', start)
        header, ref = geometry.pictures(src)
        edited, lineage = geometry.edit(src,tmp/'edit.y4m',header,ref,mode)
        paths = [tmp/'a.ts',tmp/'b.ts']
        streams = [ts.encode(s,p,case,bool(k),kernel=kernel)
                   for k,(s,p) in enumerate(zip((src,edited),paths))]
        gold = score.score(ref,lineage,[(g[0],j) for j,g in enumerate(lineage)])[1]
        a,b = [audit(tmp,build,paths,streams,gold) for build in builds]
        before, after = a[0], b[0]
        additions = after-before
        ensure(before <= after, f'{name} lost {before-after}')
        ensure(additions <= gold, f'{name} new error {additions-gold}')
        # The earlier aperture retry could not propose the two endpoints.
        # Either can now pass directly or supersede a motion warning.
        ends = {(ts.START-1,ts.START-1),(ts.STOP,ts.START)}
        ensure(all(a[1].get(p)=='motion_consensus' for p in additions-ends),
               name+' unexpected interior change')
        ensure(all(b[1].get(p)==kind or (p in after and kind=='motion_consensus')
                   for p,kind in a[1].items()), name+' unrelated warning changed')
        ensure(a[2]-b[2] == len(additions-ends), name+' veto count mismatch')
        row = dict(name=name, eligible=len(gold), prior=len(before & gold),
                   correct=len(after & gold), existing_other=sorted(before-gold),
                   added=sorted(additions), lost=0, new_other=0,
                   mixtures=sum(len(g)>1 for g in lineage),
                   streams=[s['sha256'] for s in streams])
        # A row is emitted only after its complete set of assertions.
        print(name,row['prior'],row['correct'],len(row['existing_other']),flush=True)
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('prior','candidate'):
        parser.add_argument('--'+key,type=Path,nargs=2,required=True,metavar=('CLI','FFMPEG'))
    parser.add_argument('--cache',type=Path)
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--floor-gib',type=int,default=16)
    parser.add_argument('--group',choices=('original','boundaries','interiors','scalers','regressions'),
                        required=True)
    parser.add_argument('--forward-only',action='store_true',help='Both CLIs only, in one order')
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    ensure(not args.out.exists() and args.floor_gib>=0,'Use a new output path and nonnegative reserve')
    builds = [[p.resolve(strict=True) for p in row] for row in (args.prior,args.candidate)]
    audit = forward if args.forward_only else geometry.audit
    floor = args.floor_gib*2**30
    rows = []
    specs = list(matrix(args.group))
    for label in dict.fromkeys(r[0] for r in specs):
        # Keep temporary media in the system scratch directory, separate
        # from the results. Only small records should survive a run.
        with TemporaryDirectory() as td:
            root = Path(td).resolve()
            src = m.source(bench.BY_ID[label],args.cache,root,args.offline,floor).resolve()
            for spec in specs:
                if spec[0] == label:
                    m.room(root,floor)
                    rows.append(run(root,builds,src,spec,audit))
    ensure(len(rows)==len(specs)>0,'Incomplete group')
    bench.put(args.out,dict(group=args.group,scope='forward CLI' if args.forward_only
                            else 'CLI and FFmpeg in both orders',cases=rows))


if __name__ == '__main__':
    main()
