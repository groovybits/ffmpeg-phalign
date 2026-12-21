# SPDX-License-Identifier: LGPL-2.1-or-later
"""Collect v31's real accepted maps and identify which pass supplied each pair."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
from experiments.edges import check as edges
from experiments.geometry import check as geometry
import media as m
from media import ensure
import score
import transport as ts

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / 'edges'


def cases():
    # Revisit the original errors first, then check every direction and dose.
    yield from [('bus', h, 'clean', 0, None) for h in (480, 576)]
    yield from sorted(edges.matrix('boundaries'), key=lambda s: '.20.6.' not in s[2])
    for start, kernel in ((48, 'bilinear'), (96, 'lanczos')):
        for mode in ('clean', 'single.20.6.4', 'single.26.-6.4', 'single.20.1.4',
                     'single.26.-1.4', 'single.20.6.8', 'single.26.-6.8'):
            yield 'bus', 480, mode, start, kernel


def assemble(tmp, src, spec):
    label, h, mode, start, kernel = spec
    name = f'{label}.{h}.{mode}.{start}.{kernel or "default"}'
    case = ts.CASES[2] if h == 480 else ('pal_crop', 576, 704, 704, '16:9')
    source = edges.window(src, tmp/'window.y4m', start)
    header, ref = geometry.pictures(source)
    edited, lineage = geometry.edit(source, tmp/'edit.y4m', header, ref, mode)
    files = [tmp/'a.ts', tmp/'b.ts']
    streams = [ts.encode(s, p, case, bool(k), kernel=kernel)
               for k, (s, p) in enumerate(zip((source, edited), files))]
    gold = score.score(ref, lineage, [(g[0], j) for j, g in enumerate(lineage)])[1]
    return name, files, streams, gold


def audit(tmp, build, src, spec):
    name, paths, streams, gold = assemble(tmp, src, spec)
    reports = []
    for order in (1, -1):
        data = {}
        with TemporaryDirectory(dir=tmp) as td:
            result = ts.audit(*build, True, paths[::order], streams[::order],
                              {p[::order] for p in gold}, Path(td), capture=data)
        ensure(data and not any(result['issues'].values()), name+' CLI/graph discrepancy')
        emitted = {(i,j)[::order] for i,j,_ in data['pairs']}
        recovered = {tuple(p)[::order] for p in data['regional']['added']}
        ensure(recovered <= emitted, name+' addition missing')
        warnings = {(i,j)[::order]: reason for i,j,_,reason in data['possible_mixtures']}
        ensure(not emitted.intersection(warnings), name+' unresolved duplicate')
        reports.append((emitted, recovered, warnings))
    ensure(reports[0] == reports[1], name+' order discrepancy')
    emitted, recovered, _ = reports[0]
    return dict(name=name, eligible=len(gold), correct=len(emitted & gold),
                existing_other=sorted(map(list, emitted-gold)), accepted=sorted(map(list, emitted)),
                regional=sorted(map(list, recovered)), streams=[s['sha256'] for s in streams])


def check_prior(rows):
    baseline = {}
    for file in ('original.json', 'boundaries.cli.json'):
        baseline.update({r['name']:r for r in json.loads((PREVIOUS/file).read_text())['cases']})
    for row in rows:
        if row['name'] in baseline:
            old = baseline[row['name']]
            ensure(all(row[k] == old[k] for k in ('eligible','correct','existing_other','streams')),
                   'Different previous fixture or outcome: '+row['name'])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build', nargs=2, type=Path, required=True, metavar=('CLI','FFMPEG'))
    ap.add_argument('--cache', type=Path)
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    build = [f.resolve(strict=True) for f in args.build]
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        source = m.source(bench.BY_ID['bus'], args.cache, root, args.offline, floor).resolve()
        for spec in cases():
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as td:
                row = audit(Path(td), build, source, spec)
            rows.append(row)
            print(json.dumps(row, separators=(',',':')), flush=True)
    check_prior(rows)
    bench.put(args.out, dict(scope='CLI and FFmpeg in both orders', cases=rows))


if __name__ == '__main__':
    main()
