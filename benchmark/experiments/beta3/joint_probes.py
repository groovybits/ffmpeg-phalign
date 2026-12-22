# SPDX-License-Identifier: LGPL-2.1-or-later
"""Run only the v48 pair against all 178 frozen control deliveries."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pool_probes as prior
from pool_probes import bench, cadence_probe, ensure, lines, m, moving_controls, prediction

BASELINE = 'dcd18e23267fedb4865511fecdde2f490623f2c06420c3ede79b6327ec704bc4'
SAVED = HERE / 'v48-probes.jsonl'


def baseline():
    path = prior.HERE / 'v47-probes.jsonl'
    ensure(m.sha(path) == BASELINE, 'v47 control ledger changed')
    records = lines(path)
    prior.verify(records)
    moving = iter(lines(prior.HERE / 'moving-controls.jsonl'))
    for kind, row in records:
        inputs = {k: v for k, v in row.items() if k not in ('v46', 'v47', 'stats', 'pairs')}
        if kind == 'dual':
            first = prediction.edits('later', 12)
            ids = sorted(first + [i+1 for i in first])
        elif kind == 'moving':
            ids = next(moving)['edits']
        elif kind == 'challenge':
            ids = row['edited']
        else:
            ids = row['edits']
        old = row['v47'] if kind != 'cadence' else {k: row[k] for k in ('stats', 'pairs')}
        yield kind, inputs, ids, old


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    build = [(args.v48 / name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    builds = {'v48': build}
    moving = iter(zip(moving_controls.cases(), lines(prior.HERE / 'moving-controls.jsonl'),
                      strict=True))
    current, ref = None, None
    variants = {spec[0]: spec for spec in prediction.FRESH}
    with args.out.open('x') as stream:
        for kind, inputs, _, _ in baseline():
            title = inputs['title']
            group = inputs.get('group', 'later')
            if kind == 'moving':
                (group, key, spec), original = next(moving)
                ensure((title, inputs['trial']) == (key, spec[0]), 'Motion recipe drift')
            m.room(root, floor)
            if current != (group, title):
                current = group, title
                if group == 'later':
                    ref = prior.reference(title, args.cache, root, floor)
                else:
                    src = bench.BY_ID[title]
                    ensure(src['split'] in ('development', 'evaluation'), 'Sealed input')
                    ref = m.decode(m.source(src, args.cache, root, True, floor), m.N, True)
            with TemporaryDirectory(dir=root) as temp:
                job = Path(temp)
                if kind == 'gop':
                    spec = tuple(inputs[k] for k in ('period', 'crf', 'bframes'))
                    row = prediction.sample(job, ref, group, title, spec, inputs['strength'], builds)
                elif kind == 'dual':
                    # Same paired recipe as adjacent.sample, without its v46-only diagnostic.
                    spec = variants[inputs['gop']]
                    raw = prior.sample(job, ref, title, spec, inputs['weight'], builds)
                    row = dict(title=title, gop=spec[0], weight=raw['weight'],
                               sha=raw['decoded'][1], v48=raw['v48'])
                elif kind == 'challenge':
                    row = prior.sample(job, ref, title, inputs['spec'], inputs['weight'], builds)
                elif kind == 'moving':
                    raw = moving_controls.sample(job, ref, title, spec, {'v45': build}, original)
                    row = dict(title=title, trial=raw['trial'], decoded=raw['decoded'], v48=raw['v45'])
                else:
                    ensure(kind == 'cadence', 'Unknown recipe')
                    raw = cadence_probe.sample(job, ref, title, inputs['trial'], build)
                    row = {k: raw[k] for k in inputs}
                    row['v48'] = {k: raw[k] for k in ('stats', 'pairs')}
            ensure({k: v for k, v in row.items() if k != 'v48'} == inputs, 'Delivery changed')
            print(json.dumps([kind, row], separators=(',', ':')), file=stream, flush=True)


def positions(pairs):
    ensure(all(type(i) is int and type(j) is int and i == j and 0 <= i < m.N
               for i, j in pairs), 'Clock drift')
    ids = [i for i, _ in pairs]
    ensure(ids == sorted(set(ids)), 'Duplicate or unordered pair')
    return set(ids)


def delta(old, new, ids):
    edited = set(ids)
    ensure(len(edited) == len(ids) and edited <= set(range(m.N)), 'Bad edit list')

    def verify_item(item):
        accepted = positions(item['pairs'])
        n = m.N - len(edited)
        correct = len(accepted - edited)
        stats = dict(eligible=n, ceiling=n, accepted=len(accepted), correct=correct,
                     no_pairs=int(not accepted), mixed=len(edited), mixed_accepted=len(accepted & edited),
                     wrong_time=0, ambiguous=0, one_off=0, repeated_on_time=0, foreign=0,
                     foreign_accepted=0, instants=n, instants_found=correct)
        ensure(item['stats'] == stats, 'Score drift')
        return accepted

    before, after = map(verify_item, (old, new))
    lost, added_other = (before - after) - edited, (after - before) & edited
    ensure(not lost and not added_other, f'lost clean {sorted(lost)}, added blends {sorted(added_other)}')
    # The v47 cadence ledger did not retain the veto list. Other groups
    # must preserve every coordinate that reached temporal screening.
    if 'removed' in old:
        prior_veto, veto = (positions(x['removed']) for x in (old, new))
        ensure(not prior_veto & before and not veto & after and
               before | prior_veto == after | veto, 'Changed pre-screen map or invalid veto list')
    return dict(cases=1, correct=len(after - edited), eligible=m.N-len(edited), accepted=len(after),
                blends=len(after & edited), withheld=len(before - after), gained=len(after - before),
                lost=len(lost), added_other=len(added_other))


def verify(rows):
    totals = {}
    ensure(len(rows) == 178, 'Incomplete controls')
    motion_groups = iter(group for group, _, _ in moving_controls.cases())
    for i, ((label, item), (kind, inputs, ids, old)) in enumerate(zip(rows, baseline(), strict=True)):
        ensure(label == kind and {k: v for k, v in item.items() if k != 'v48'} == inputs,
               f'Control {i} changed recipe or decoded input')
        group = inputs.get('group', kind)
        if kind == 'moving':
            group = 'interruption' if next(motion_groups) == 'original' else 'later_motion'
        try:
            change = delta(old, item['v48'], ids)
        except ValueError as exc:
            raise ValueError(f'Control {i} {group} {inputs["title"]}: {exc}') from exc
        totals.setdefault(group, Counter()).update(change)
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--v48', type=Path)
    p.add_argument('--cache', type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    target = p.add_mutually_exclusive_group()
    target.add_argument('--out', type=Path, help='Generate a new ledger and verify it')
    target.add_argument('--check', type=Path, help='Validate an existing ledger')
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.v48 and args.floor_gib >= 0, 'Missing build, cache or valid floor')
        generate(args)
    elif args.cache or args.v48:
        p.error('--out is required to run the matcher')
    rows = lines(args.out or args.check or SAVED)
    totals = verify(rows)
    if (args.out or args.check) and SAVED.exists():
        ensure(rows == lines(SAVED), 'v48 control replay changed')
    for key, value in totals.items():
        print(key, dict(value))


if __name__ == '__main__':
    main()
