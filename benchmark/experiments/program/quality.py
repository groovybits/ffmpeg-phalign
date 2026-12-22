# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check full-frame metric inputs for the actual recovered ticker pairs."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from challenge import test, ensure, room
import compare
from experiments.normalize.downstream import metrics


def check(tmp, build, sources, starts, record, old):
    paths, streams, gold, identical = test.assemble(tmp, sources, record['name'].split('.'), starts)
    cli, ff = build
    proc = compare._invoke([cli, *compare.FLAGS, '--regional-recovery', *paths],
                           allowed=(0,2), env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
    report = json.loads(proc.stdout)
    selected = [p[:2] for p in report['pairs']]
    expected = set(map(tuple, record['pairs']))
    adds = expected - set(map(tuple, old['pairs']))
    ensure([s['sha256'] for s in streams]==record['streams']==old['streams'], 'Input drift')
    ensure(selected==record['pairs'] and expected<=gold and not identical, 'Program time mismatch')
    ensure(sorted(adds)==list(map(tuple, report['regional']['ticker_added'])), 'Attribution mismatch')
    if not selected:
        return 0,0
    raw = [tmp/'a.yuv', tmp/'b.yuv']
    size = 704*480*3//2
    for k,path in enumerate(paths):
        data = compare._invoke([ff, '-nostdin', '-v', 'error', *test.ts.INPUT, path,
                                '-map', '0:v:0', '-pix_fmt', '+yuv420p', *test.ts.RAW, '-']).stdout
        ensure(len(data)==size*streams[k]['frames'], 'Wrong decode count')
        with raw[k].open('xb') as out:
            for pair in selected:
                pos = pair[k]*size
                out.write(data[pos:pos+size])
    direct = tmp/'direct'
    direct.mkdir()
    actual = metrics(ff, tmp, paths, True)
    reference = metrics(ff, direct, raw, False, '704x480')
    ensure(actual==reference and all(len(v)==len(expected) for v in actual), 'Full picture drift')
    return len(selected),len(adds)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build', nargs=2, type=Path, required=True)
    ap.add_argument('--cache', type=Path, required=True)
    ap.add_argument('--results', type=Path, required=True)
    ap.add_argument('--floor-gib', type=int, default=16)
    args = ap.parse_args()
    out = args.results/'quality-ticker.json'
    ensure(args.floor_gib>=0 and not out.exists(), 'Check reserve and output')
    floor = args.floor_gib*2**30
    build = [p.resolve(strict=True) for p in args.build]
    evidence = []
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        sources = {k:test.m.source(test.bench.BY_ID[k], args.cache,root,True,floor).resolve()
                   for k in test.STARTS}
        for file,starts in [('candidate.json',test.STARTS),('candidate-fresh.json',test.FRESH)]:
            rows = json.loads((args.results/file).read_text())['cases']
            old = json.loads((Path(test.__file__).with_name(file)).read_text())['cases']
            for row,before in zip(rows,old,strict=True):
                if not row['eligible'] or not row['name'].endswith('.different'):
                    continue
                room(root,floor)
                with TemporaryDirectory(dir=root) as tmp:
                    count,added = check(Path(tmp), build, sources, starts, row, before)
                print(file,row['name'],count,added,flush=True)
                evidence.append(dict(file=file,name=row['name'],verified=count,added=added))
    ensure(len(evidence)==8, 'Incomplete target group')
    test.bench.put(out,dict(metrics=['PSNR','SSIM','VMAF NEG'],cases=evidence))


if __name__=='__main__':
    main()
