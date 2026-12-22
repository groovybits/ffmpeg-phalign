# SPDX-License-Identifier: LGPL-2.1-or-later
"""Separate the effect of early edits and a 1% blend at Crew A33/B28."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from exchange import EARLY, TARGET, fixture, ensure, room, probe
from context_edges import control, lines, m
import predict

SAVED = HERE/'crew-rate.jsonl'
PROFILES = ('g15', 'ip', 'intra', 'fixed')


def recipes():
    for rate in ('crf', 'qp'):
        for profile in PROFILES:
            for early in (False, True):
                for mixed in (False, True):
                    yield rate, profile, early, mixed


def delivery(path, raw, rate, profile):
    # Reuse the verified transport recipe and change just rate control.
    if rate == 'crf' and profile != 'fixed':
        predict.encode(path, raw, profile, [])
        return
    invoke = predict.compare._invoke

    def settings(command):
        i = command.index('-crf')
        ensure(command[i+1] == '23', 'Unexpected quality setting')
        params = ['ipratio=1', 'pbratio=1', 'aq-mode=0'] if rate == 'qp' else []
        if profile == 'fixed':
            params.append('b-adapt=0')
        args = ['-'+rate, '23', '-x264-params', ':'.join(params)]
        return invoke([*command[:i], *args, *command[i+2:]])

    with patch.object(predict.compare, '_invoke', settings):
        predict.encode(path, raw, 'g15' if profile == 'fixed' else profile, [])


def trials(root, args):
    test = fixture.test
    floor = args.floor_gib*2**30
    room(root, floor)
    src = m.source(test.bench.BY_ID['crew'], args.cache, root, True, floor).resolve()
    paths, meta, gold, _ = test.assemble(root, {'crew': src}, ('crop', 'crew', 'crew', 'different'),
                                         {'crew': 48})
    ensure(len(gold) == 43 and TARGET in gold, 'Changed source edit map')
    tools = {v: [(getattr(args, v)/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
             for v in ('v49', 'v50')}
    hashes = {k: list(map(m.sha, v)) for k, v in tools.items()}
    ensure(all(a != b for a, b in zip(*hashes.values())), 'Two distinct builds required')
    for rate, profile, early, mixed in recipes():
        room(root, floor)
        edits = EARLY*early + (33,)*mixed
        holes = {p for p in gold if p[0] in edits}
        with TemporaryDirectory(dir=root) as tmp:
            job = Path(tmp)
            if edits:
                fixture.changed(job, src, 48, 'crew', 'crop', holes, 1)
            raw = job/'variant.y4m' if edits else root/'stamped1.y4m'
            path = job/'test.ts'
            delivery(path, raw, rate, profile)
            info, _, types = probe(path, 'g15' if profile == 'fixed' else profile, [])
            pixels = fixture.decode(tools['v50'][1], path, 43)
            frames = [sha256(f.tobytes()).hexdigest() for f in pixels]
            row = dict(spec=[rate, profile, early, mixed], frames=frames, types=types,
                       bitstream=info['sha256'], reference=meta[0]['sha256'])
            for version, build in tools.items():
                pair, _ = fixture.measure(job, build, [paths[0], path], [meta[0], info], gold-holes)
                row[version] = sorted(pair)
            yield row
    ensure(hashes == {k: list(map(m.sha, v)) for k, v in tools.items()}, 'Build changed')


def verify(rows):
    maps, counts = {}, {}
    reference = rows[0]['reference']
    for spec, row in zip(recipes(), rows, strict=True):
        rate, profile, early, mixed = spec
        ensure(tuple(row['spec']) == spec and row['reference'] == reference, 'Wrong control')
        frames = row['frames']
        ensure(len(frames) == len(row['types']) == 43 and all(len(f) == 64 for f in frames),
               'Incorrect decoded frame count')
        if rate == 'crf' and profile == 'g15':
            old = control((early, mixed, 15))
            ensure(frames[28] == old['center'] and row['bitstream'] == old['bitstream'],
                   'Original Crew transport changed')
        group = counts.setdefault((rate, profile), Counter())
        maps[spec] = row
        before, pairs = [set(map(tuple, row[v])) for v in ('v49', 'v50')]
        ensure(all(len(row[v]) == len(set(map(tuple, row[v]))) for v in ('v49', 'v50')),
               'Repeated pair')
        edits = EARLY*early + (33,)*mixed
        truth = {(j + 5*(j >= 21), j) for j in range(43)}
        truth = {(a, b) for a, b in truth if a not in edits}
        group.update(correct=len(pairs & truth), eligible=len(truth), other_wrong=len(pairs-truth-{TARGET}),
                     lost=len((before-pairs) & truth), gained=len((pairs-before) & truth),
                     new_wrong=len(pairs-before-truth), removed_wrong=len(before-pairs-truth),
                     target_wrong=int(mixed and TARGET in pairs), target_missed=int(not mixed and TARGET not in pairs))
        if early:
            prior = maps[rate, profile, False, mixed]
            group.update(center_changed=int(prior['frames'][28] != frames[28]),
                         decision_changed=int((list(TARGET) in prior['v50']) != (TARGET in pairs)))
        if mixed:
            prior = maps[rate, profile, early, False]
            different = [i for i in range(43) if prior['frames'][i] != frames[i]]
            group.update(visible=int(28 in different), spill=len(set(different)-{28}))
    ensure(len({r['types'] for r in rows if r['spec'][1] == 'fixed'}) == 1,
           'Fixed schedule changed')
    return counts


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('v49', 'v50', 'cache', 'out'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.v49 and args.v50 and args.cache and args.floor_gib >= 0, 'Missing inputs')
        with TemporaryDirectory(dir=args.out.parent) as tmp, args.out.open('x') as output:
            for row in trials(Path(tmp).resolve(), args):
                print(json.dumps(row, separators=(',', ':')), file=output, flush=True)
    rows = lines(args.out or SAVED)
    for key, count in verify(rows).items():
        print(key, dict(count))
    if args.out and SAVED.exists():
        ensure(rows == lines(SAVED), 'Changed delivery')
