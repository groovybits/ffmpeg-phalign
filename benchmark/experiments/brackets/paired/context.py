# SPDX-License-Identifier: LGPL-2.1-or-later
"""Separate early, target and late edits on Crew 48 without changing the delivery profile."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from design import GOLD


def cases():
    for early, target, late in product((0, 1), repeat=3):
        yield [11, 13, 15]*early + [33]*target + [45]*late


def run(root, build, cache, baseline, floor):
    from run import fixture, probe, ensure, room, np
    test = fixture.test
    src = test.m.source(test.bench.BY_ID['crew'], cache, root, True, floor).resolve()
    paths, meta, gold, _ = test.assemble(root, {'crew':src}, ('crop','crew','crew','different'), {'crew':48})
    ensure(gold == set(GOLD), 'Changed cut')
    for ids in cases():
        room(root, floor)
        with TemporaryDirectory(dir=root) as tmp:
            job = Path(tmp)
            holes = {(i,j) for i,j in GOLD if i in ids}
            b = fixture.changed(job, src, 48, 'crew', 'crop', holes, 1)[0] if ids else paths[1]
            info, keys, types = probe(b, 'g15', [])
            streams = [meta[0]['sha256'], info['sha256']]
            # Three cells have already run on this exact pair of encoded files.
            if tuple(ids) in baseline:
                saved = baseline[tuple(ids)]
                ensure(saved['streams'] == streams and saved['types'] == types, 'Replay drift')
                pairs = saved['pairs']
            else:
                pairs, _ = fixture.measure(job, build, [paths[0], b], [meta[0], info], gold-holes)
                pairs = sorted(pairs)
            decoded = fixture.decode(build[1], b, 43)
            if not ids:
                clean = decoded.copy()
            diff = decoded != clean
            changes = [np.count_nonzero(diff[:, a:b], axis=(1,2)).tolist()
                       for a,b in ((0,480), (480,600), (600,720))]
            yield dict(edits=ids, streams=streams, keys=keys, types=types, pairs=pairs,
                       center=sha256(decoded[28].tobytes()).hexdigest(), changed_yuv=changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('build','cache','measurements','out'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--floor-gib', type=int, default=16)
    args = parser.parse_args()
    if args.floor_gib < 0:
        parser.error('negative reserve')
    old = {tuple(r['edits']):r for r in map(json.loads, args.measurements.read_text().splitlines())
           if r['start'] == 48 and r['codec'] == 'h264' and r['sign'] != -1}
    if set(old) != {(), (33,), (11,13,15,33,45)}:
        parser.error('Missing Crew controls')
    build = [(args.build/k).resolve(strict=True) for k in ('framealign','ffmpeg')]
    with TemporaryDirectory(dir=args.out.parent) as tmp, args.out.open('x') as out:
        for row in run(Path(tmp).resolve(), build, args.cache, old, args.floor_gib * 2**30):
            print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
            print(row['edits'], [33,28] in list(map(list,row['pairs'])),
                  [c[28] for c in row['changed_yuv']], flush=True)
