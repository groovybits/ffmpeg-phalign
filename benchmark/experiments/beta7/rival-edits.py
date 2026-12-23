# SPDX-License-Identifier: LGPL-2.1-or-later
"""Development-only perturbations. Force an edit at a previously proposed site.
This isolates the second pass. Anchor coordinates stay frozen, pixels do not.
"""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
a = runpy.run_path(str(HERE/'vote-audit.py'))
m, bench, ensure, budget = (a[k] for k in ('m', 'bench', 'ensure', 'budget'))
W, H = a['W'], a['H']
VARIANTS = [('Y6', 0, 6), ('Y18', 0, 18), ('Cr17', 2, 17), ('Y56', 0, 56)]


def region(x, y, plane):
    scale = 2 if plane else 1
    start = W*H + (plane-1)*W*H//4 if plane else 0
    return [start + v*(W//scale) + u for v in range(y//scale, (y+12)//scale)
            for u in range(x//scale, (x+16)//scale)]


def exercise(name, row, ref, other, anchors, ij, reference, exe):
    images = a['delivered'](ref, other, row)
    clock = row['pts_ms']
    raw, _, _, rate, _, _ = m.progressive(ref, row['case'], other)
    i, j = ij
    ensure(raw[j] == ref[i], 'Not a clean coordinate')
    ensure(a['probe'](exe, images, clock, anchors, [ij]) == [reference], 'Check clean result')
    seed = sha256(name.encode()).digest()
    x, y = 2*(seed[0] % ((W-16)//2+1)), 2*(seed[1] % ((H-12)//2+1))
    center = slice(j*m.SIZE, (j+1)*m.SIZE)
    base = images[1][center]
    edits = {}
    for key, plane, step in VARIANTS:
        indices = region(x, y, plane)
        changed = bytearray(raw[j])
        direction = 1 if sum(changed[p] for p in indices) < 128*len(indices) else -1
        for p in indices:
            changed[p] = max(0, min(255, changed[p]+direction*step))
        ensure(changed != raw[j], 'Empty change')
        edited = list(raw)
        edited[j] = bytes(changed)
        data, stamps = a['encode'](edited, rate, row['case'])
        ensure(stamps == clock[1] and len(data)==len(images[1]), 'Changed clock or length')
        test = data[center]
        delta = [abs(test[p]-base[p]) for p in indices]
        score, = a['probe'](exe, [images[0], data], clock, anchors, [ij])
        edits[key] = dict(step=direction*step, whole=data!=images[1], center=test!=base,
                          inside=sum(d>0 for d in delta), peak=max(delta), result=score,
                          sha256=sha256(data).hexdigest())
    return dict(ij=ij, xy=[x,y], clean=reference, edits=edits)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('clock', type=Path)
    p.add_argument('rival', type=Path)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--checkpoints', type=Path, required=True)
    p.add_argument('--baseline', type=Path, default=HERE/'rival-dev.json')
    p.add_argument('--stop-file', type=Path)
    p.add_argument('--verify', type=Path)
    args = p.parse_args()
    args.checkpoints.mkdir(parents=True, exist_ok=True)
    prior = json.loads(args.baseline.read_bytes())
    ensure(prior['split']=='development', 'Development only')
    files = [Path(__file__), HERE/'vote-audit.py', HERE/'hole-budget.py', args.baseline,
             args.clock, args.rival, Path(m.__file__)]
    version = a['checksum']([m.sha(f) for f in files] +
                           [m.sha(Path(shutil.which(x))) for x in ('ffmpeg', 'ffprobe')])
    results = {}
    for name, row, trace, accepted, offers in budget['inventory'](args.clock):
        if name not in prior['cases']:
            continue
        ensure(row['split']=='development' and
               budget['fc'].category(row['case']) in ('edits','compression'), 'Scope changed')
        positions = sorted(offers['phase'])
        baseline = prior['cases'][name]['rows']
        sites = [(ij,r) for ij,r in zip(positions,baseline,strict=True) if r[3] and not r[5]]
        if not sites:
            continue
        if args.stop_file and args.stop_file.exists():
            raise RuntimeError('Foreground work started')
        ij, reference = sites[0]
        ensure(ij in budget['fc'].validate_truth(row)-accepted, 'Wrong baseline')
        def load(ident):
            entry = bench.BY_ID[ident]
            ensure(entry['split']=='development' and entry['kind']=='progressive', 'Invalid source')
            path = m.source(entry, args.cache, args.checkpoints, True, a['FLOOR'])
            return m.decode(path, m.N, True)
        def calculate():
            ensure(shutil.disk_usage(args.checkpoints).free >= a['FLOOR']+2**20, 'Space floor')
            source = row['source']
            other = load(bench.BY_ID[source]['other']) if row['case']=='ad_insert' else None
            return exercise(name, row, load(source), other, trace['pairs'], list(ij), reference, args.rival)
        signature = a['checksum']([version, name, trace['pairs'], ij, row['decoded_sha256'], row['pts_ms']])
        results[name] = a['checkpoint'](args.checkpoints/(name+'.json'), signature, calculate)
        print(name, file=sys.stderr, flush=True)
    ensure(len(results)==14, 'Unexpected number of sites')
    if args.verify:
        ensure(results == json.loads(args.verify.read_bytes()), 'Changed controls')
        print('Verified 56 targeted changes at 14 sites')
    else:
        print(json.dumps(results,sort_keys=True))


if __name__ == '__main__':
    main()
