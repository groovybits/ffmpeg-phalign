# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test reverse mixtures against clean followers at a fixed GOP length and CRF."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pool_probes import bench, edits, ensure, lines, m, sample

# Use the final 120 pictures of each 300-picture clip. These windows overlap
# earlier experiments. Vary only B-frame allowance within each recipe.
START = 180
SETTINGS = ((32, 26, 0), (32, 26, 3))
FORWARD = set(edits('later', 12))
FOLLOWERS = {i+1 for i in FORWARD}
INTERRUPTION = {64, 65}  # Both pictures stay unedited in every delivery.


def cases():
    for name in ('mobile', 'crew'):
        for spec in SETTINGS:
            # None is an untouched delivery. Zero leaves only forward edits.
            for weight in (None, 0, 1, 3, 6, 12):
                yield name, spec, weight


def reference(name, cache, root, floor):
    row = bench.BY_ID[name]
    ensure(row['track'] == 'core' and row['split'] in ('development', 'evaluation'),
           'Unexpected source')
    source = m.source(row, cache, root, True, floor)
    frames = m.decode(source, START + m.N, True)[START:]
    ensure(len(set(frames)) == m.N, 'Repeated reference')
    for i in FORWARD:
        ensure(m.mix(frames[i], frames[i+1], 12) != frames[i], 'Invisible forward edit')
        for weight in (1, 3, 6, 12):
            ensure(m.mix(frames[i+1], frames[i], weight) != frames[i+1], 'Invisible reverse edit')
    return frames


def generate(args):
    tools = [(args.build/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    digests = [m.sha(path) for path in tools]
    folder = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    previous = None
    with args.out.open('x') as out:
        for name, spec, weight in cases():
            m.room(folder, floor)
            if name != previous:
                frames = reference(name, args.cache, folder, floor)
                previous = name
            with TemporaryDirectory(dir=folder) as temp:
                row = sample(Path(temp), frames, name, spec, weight, {'result': tools})
            row.update(start=START, build=digests)
            print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
    ensure(digests == [m.sha(path) for path in tools], 'Build changed during run')


def positions(pairs):
    ensure(all(i == j and 0 <= j < m.N for i, j in pairs), 'Off-clock pair')
    ids = [i for i, _ in pairs]
    ensure(ids == sorted(set(ids)), 'Repeated or unordered pair')
    return set(ids)


def validate(row, name, spec, weight):
    ensure((row['title'], row['start'], tuple(row['spec']), row['weight']) ==
           (name, START, spec, weight), 'Recipe drift')
    mixed = set() if weight is None else FORWARD
    if weight:
        mixed = mixed | FOLLOWERS
    ensure(row['edited'] == sorted(mixed) and mixed.isdisjoint(INTERRUPTION),
           'Changed edit pattern')
    item = row['result']
    kept = positions(item['pairs'])
    blocked = positions(item['removed'])
    ensure(kept.isdisjoint(blocked), 'Blocked pair emitted')
    expected = dict(accepted=len(kept), eligible=m.N-len(mixed), correct=len(kept-mixed),
                    mixed=len(mixed), mixed_accepted=len(kept & mixed), wrong_time=0)
    ensure(all(item['stats'][k] == v for k, v in expected.items()), 'Score mismatch')
    return kept, blocked, mixed


def compare(before, after, edits):
    return dict(restored=len((after-before)-edits), lost=len((before-after)-edits),
                excluded=len((before-after) & edits), new_wrong=len((after-before) & edits))


def verify(rows, baseline=None):
    totals = {}
    refs = {}
    for row, old, recipe in zip(rows, baseline if baseline is not None else rows,
                                cases(), strict=True):
        name, spec, weight = recipe
        kept, blocked, mixed = validate(row, *recipe)
        before, old_blocked, _ = validate(old, *recipe)
        ensure(row['decoded'] == old['decoded'], 'Different decoded inputs')
        ensure(refs.setdefault(name, row['decoded'][0]) == row['decoded'][0], 'Reference drift')
        ensure(row['build'] == rows[0]['build'] and
               (baseline is None or old['build'] == baseline[0]['build']), 'Mixed builds')
        group = 'untouched' if weight is None else 'reverse' if weight else 'forward'
        count = totals.setdefault(group, Counter())
        count.update(cases=1, correct=len(kept-mixed), eligible=m.N-len(mixed),
                     accepted=len(kept), blends=len(kept & mixed),
                     clean_vetoes=len(blocked-mixed), **compare(before, kept, mixed))
        if group != 'untouched':
            count.update(interruption_accepted=len(kept & INTERRUPTION),
                         interruption_vetoed=len(blocked & INTERRUPTION),
                         interruption_restored=len((kept-before) & INTERRUPTION),
                         clean_vetoes_recovered=len((kept & old_blocked)-mixed))
        if group == 'forward':
            count.update(clean_followers=len(kept & FOLLOWERS),
                         missed_followers=len(FOLLOWERS-kept),
                         vetoed_followers=len(blocked & FOLLOWERS))
        if group == 'reverse':
            count.update(reverse_accepted=len(kept & FOLLOWERS),
                         reverse_withheld=len(FOLLOWERS-kept))
    total = Counter()
    for counts in totals.values():
        total.update(counts)
    totals['total'] = total
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache', 'build', 'out', 'baseline', 'check'):
        p.add_argument('--'+key, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.check:
        if args.out or args.build or args.cache:
            p.error('--check reads a saved run only')
    elif not (args.cache and args.build and args.out and args.floor_gib >= 0):
        p.error('Provide --cache, --build and --out with nonnegative space floor')
    baseline = lines(args.baseline) if args.baseline else None
    if baseline is not None:
        verify(baseline)
    if not args.check:
        generate(args)
    totals = verify(lines(args.check or args.out), baseline)
    for name, counts in totals.items():
        print(name, dict(counts))
    ensure(not totals['total']['lost'] and not totals['total']['new_wrong'],
           'Lost correct match or new wrong acceptance')


if __name__ == '__main__':
    main()
