# SPDX-License-Identifier: LGPL-2.1-or-later
"""Additional timing checks, including the G12 regression used in development."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from predict import PROFILES, encode, probe, fixture, ensure, room, sha

WINDOWS = {'crew': 84, 'bus': 59, 'akiyo': 140}
# Include a delivery on the first G12 boundary, and positions on both sides
# of the deletion, away from the first and final pictures.
POSITIONS = (7, 12, 18, 30, 35, 41)
LENGTHS = (12, 24)


def cases(root, srcs, title, builds, floor):
    spec = 'crop', title, title, 'different'
    paths, meta, gold, _ = fixture.test.assemble(root, srcs, spec, WINDOWS)
    holes = {p for p in gold if p[0] in POSITIONS}
    amount = 4 if title == 'akiyo' else 1
    for dose in (0, -amount, amount):
        with TemporaryDirectory(dir=root) as td:
            folder = Path(td)
            raw = root/'stamped1.y4m'
            if dose:
                fixture.changed(folder, srcs[title], WINDOWS[title], title, 'crop', holes, dose)
                raw = folder/'variant.y4m'
            truth = gold - holes if dose else gold
            for limit in LENGTHS:
                profile = f'g{limit}'
                room(root, floor)
                path = folder/(profile+'.ts')
                encode(path, raw, profile, [])
                info, keys, types = probe(path, profile, [])
                old, new = [fixture.measure(folder, build, [paths[0], path],
                                            [meta[0], info], truth)[0] for build in builds]
                ensure(old & truth <= new <= old, 'Good pair lost or new acceptance')
                yield dict(title=title, start=WINDOWS[title], dose=dose, profile=profile,
                           keys=keys, types=types, raw=sha(raw), streams=[meta[0]['sha256'],info['sha256']],
                           edits=sorted(gold-truth), before=sorted(old), after=sorted(new),
                           wrong=sorted(new-truth))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('cache', 'before', 'after', 'out'):
        p.add_argument('--' + k, type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    ensure(args.floor_gib >= 0, 'Negative disk reserve')
    floor = args.floor_gib * 2**30
    builds = [[d.resolve()/k for k in ('framealign','ffmpeg')] for d in (args.before,args.after)]
    PROFILES.update({f'g{k}': (k,2) for k in LENGTHS})
    with args.out.open('x') as out:
        for title in WINDOWS:
            with TemporaryDirectory(dir=args.out.parent) as td:
                root = Path(td).resolve()
                room(root, floor)
                srcs = {title:fixture.test.m.source(fixture.test.bench.BY_ID[title], args.cache,
                                                    root, True, floor).resolve()}
                for row in cases(root, srcs, title, builds, floor):
                    print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
                    print(title, row['profile'], row['dose'], len(row['after']), row['wrong'], flush=True)


if __name__ == '__main__':
    main()
