# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare prior and candidate pairs on geometry changes and true mixtures."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
import media as m
from media import ensure
import score
import transport as ts


def pictures(path):
    with path.open('rb') as file:
        header = file.readline()
        ensure(b'W352 H288' in header, 'This recipe needs the pinned CIF source')
        frames = []
        for _ in range(ts.N):
            ensure(file.readline().startswith(b'FRAME'), 'CIF frame boundary')
            frame = file.read(352*288*3//2)
            ensure(len(frame) == 352*288*3//2, 'CIF frame length')
            frames.append(frame)
    return header, frames


def edit(source, path, header, ref, mode):
    ids = list(range(ts.N))
    if mode == 'hold':
        ids[8:12] = [7]*4
        ids[33:39] = range(27,33)
    lineage = [[i] for i in ids]
    frames = [ref[i] for i in ids]
    changes = []
    if mode.startswith('mix'):
        changes = [(i,step,int(mode[3:])) for i,step in
                   [(2,1),(9,-1),(16,1),(27,-1),(34,1),(41,-1),(45,1)]]
    elif mode.startswith('cycle'):
        changes = [(i,1,int(mode[5:])) for i in range(2,47,4)]
    elif mode.startswith('single'):
        _, pos, direction, amount = mode.split('.')
        changes = [(int(pos),int(direction),int(amount))]
    for i, step, dose in changes:
        frames[i] = m.mix(ref[i],ref[i+step],dose)
        lineage[i] = [i,i+step]
    if mode == 'clean':
        path = source
    else:
        ensure(changes or mode == 'hold', 'Unknown change')
        with path.open('xb') as file:
            file.write(header)
            for frame in frames:
                file.write(b'FRAME\n'+frame)
    return path, lineage[:ts.START]+lineage[ts.STOP:]


def audit(root, build, paths, streams, gold):
    reports = []
    for order in (1,-1):
        data = {}
        with TemporaryDirectory(dir=root) as temp:
            report = ts.audit(*build, True, paths[::order], streams[::order],
                              {p[::order] for p in gold}, Path(temp), capture=data)
        ensure(data and not any(report['issues'].values()), 'Graph and CLI parity failed')
        pairs = {(i,j)[::order] for i,j,_ in data['pairs']}
        blocked = {(i,j)[::order]:kind for i,j,_,kind in data['possible_mixtures']}
        ensure(not pairs.intersection(blocked), 'Stale mixture records')
        reports.append((pairs, blocked, data['regional']['prior_vetoes']))
    ensure(reports[0] == reports[1], 'Reverse input order changed the map or reasons')
    return reports[0]


def run(root, name, source, case, mode, builds):
    m.room(root, 16*2**30)
    with TemporaryDirectory(dir=root) as td:
        tmp = Path(td)
        header, ref = pictures(source)
        changed, lineage = edit(source, tmp/'input.y4m', header, ref, mode)
        paths = [tmp/'a.ts',tmp/'b.ts']
        streams = [ts.encode(s, p, case, bool(k))
                   for k,(s,p) in enumerate(zip((source,changed),paths))]
        gold = score.score(ref, lineage, [(g[0],j) for j,g in enumerate(lineage)])[1]
        before, after = [audit(tmp, build, paths, streams, gold) for build in builds]
        old, new = before[0], after[0]
        delta = new-old
        ensure(old <= new, name+' lost pair')
        ensure(delta <= gold, name+' incorrect or nonunique addition')
        ensure(all(before[1].get(p) == 'motion_consensus' for p in delta),
               name+' unexpected change to a different decision')
        ensure(all(p in new or after[1].get(p) == v for p,v in before[1].items()),
               'Unrelated mixture warning changed')
        ensure(before[2]-after[2] == len(delta), 'Incorrect veto counts')
        row = dict(name=name, eligible=len(gold), original=len(old & gold),
                   correct=len(new & gold), existing_other=len(old-gold),
                   added=sorted(delta), lost=len(old-new), new_other=len(delta-gold),
                   before_vetoes=before[2], after_vetoes=after[2],
                   mixtures=sum(len(g)>1 for g in lineage), streams=streams)
        print(name, row['original'], row['correct'], row['existing_other'], flush=True)
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('prior','candidate'):
        parser.add_argument('--'+option,nargs=2,required=True,type=Path,metavar=('CLI','FFMPEG'))
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--cache',type=Path)
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--sweep',action='store_true',help='All 60 isolated 1 percent tests')
    args = parser.parse_args()
    root = args.out.resolve().parent
    ensure(not args.out.exists(), 'Choose an unused output path')
    builds = [[p.resolve(strict=True) for p in pair] for pair in (args.prior,args.candidate)]
    rows = []
    # The 30 coordinates blocked in the original 704x480 Bus comparison.
    targets = [1,2,3,4,5,6,8,9,10,*range(12,20),*range(33,44),45,46]
    ensure(len(set(targets)) == 30, 'Unexpected target count')
    matrix = dict(bus=['clean','mix1','mix2','mix4','mix12','cycle2','hold',
                       'single.14.1.1','single.17.-1.1','single.45.1.1'],
                  foreman=['clean','mix1'], mobile=['clean','cycle4'],crew=['clean'])
    if args.sweep:
        matrix = {'bus':[f'single.{i}.{s}.1' for i in targets for s in [-1,1]]}
    with TemporaryDirectory(dir=root) as td:
        for label, modes in matrix.items():
            src = m.source(bench.BY_ID[label],args.cache,Path(td),args.offline,16*2**30).resolve()
            for mode in modes:
                name = label+'.ntsc.'+mode
                row = run(root,name,src,ts.CASES[2],mode,builds)
                if name == 'bus.ntsc.clean':
                    ensure(row['before_vetoes'] == len(targets) and row['added'], 'Missing target')
                    ensure(set(i for i,j in row['added'])<=set(targets), 'Different target')
                rows.append(row)
            if label == 'bus' and not args.sweep:
                for mode in ('clean', 'single.13.-1.3'):
                    rows.append(run(root,'bus.pal.'+mode,src,('pal_crop',576,704,704,'16:9'),mode,builds))
    bench.put(args.out,rows)


if __name__ == '__main__':
    main()
