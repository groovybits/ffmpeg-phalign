# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check that the three newly withheld Bus pictures never reach downstream metrics."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from check import audit, bench, ensure, m, parser, pinned
import compare
from experiments.normalize.downstream import metrics


def run(tmp, source, build, spec, before):
    name, paths, streams, truth = audit.assemble(tmp,source,spec)
    ensure(before['streams'] == [s['sha256'] for s in streams], 'Different input')
    cli, ff = build
    result = compare._invoke([cli, *compare.FLAGS, '--regional-recovery', *paths],
                             env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
    report = json.loads(result.stdout)
    selected = [(i,j) for i,j,_ in report['pairs']]
    expected = [tuple(p) for p in before['accepted'] if p not in before['existing_other']]
    ensure(selected == expected and selected and set(selected) <= truth, 'Wrong coordinates')
    ensure([20,20] in report['regional']['initial_withheld'] and
           any(p[:2] == [20,20] for p in report['possible_mixtures']), 'Missing mix annotation')
    size = 704*spec[1]*3//2
    raw = [tmp/'a.yuv',tmp/'b.yuv']
    for k,path in enumerate(paths):
        data = compare._invoke([ff, '-nostdin', '-v', 'error', *audit.ts.INPUT, path,
                                '-map', '0:v:0', '-pix_fmt', '+yuv420p', *audit.ts.RAW, '-']).stdout
        ensure(len(data) == size * streams[k]['frames'], 'Partial decode')
        with raw[k].open('xb') as out:
            for p in expected:
                out.write(data[p[k]*size:(p[k]+1)*size])
    direct = tmp/'direct'
    direct.mkdir()
    actual = metrics(ff,tmp,paths,True)
    reference = metrics(ff,direct,raw,False,f'704x{spec[1]}')
    ensure(actual == reference and all(len(v)==len(expected) for v in actual),
           'Different downstream metrics')
    print(name, len(expected), 'verified through PSNR, SSIM and VMAF NEG')
    return dict(name=name, withheld=[20,20], verified_pairs=len(expected))


if __name__ == '__main__':
    args = parser().parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    build = [p.resolve(strict=True) for p in args.build]
    results = []
    with TemporaryDirectory() as td:
        root = Path(td).resolve()
        src = m.source(bench.BY_ID['bus'],args.cache,root,args.offline,floor).resolve()
        for spec,row in pinned():
            if spec[0] != 'bus' or spec[3] or not row['existing_other']:
                continue
            m.room(root,floor)
            with TemporaryDirectory(dir=root) as d:
                results.append(run(Path(d),src,build,spec,row))
    ensure(len(results) == 3, 'Unexpected regression count')
    bench.put(args.out, dict(metrics=['PSNR','SSIM','VMAF NEG'], cases=results))
