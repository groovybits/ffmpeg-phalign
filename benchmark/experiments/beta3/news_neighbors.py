# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare motion and clean interruptions in two 120-picture News windows."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pool_probes import bench, ensure, execute, lines, m
from fresh_neighbors import compare, positions


def cases():
    for start in (0, 120):
        for name in ('clean', 'forward', 'back', 'pause'):
            yield start, name, 3
        if start == 0:
            yield start, 'shift', 3
            for skip in range(53, 104, 5):
                yield start, f'skip-{skip}', 3
        for name in ('clean', 'forward'):
            yield start, name, 0


def recipe(name):
    # In the backward delivery each target is one picture earlier, with
    # its own previous picture as donor. The shifted trial needs a successor.
    ids = set(range(8, m.N-1, 5))
    skip = set()
    if name == 'clean':
        ids = set()
    elif name == 'back':
        ids = {i-1 for i in ids}
    elif name == 'shift':
        ids = {i+1 for i in ids if i+2 < m.N}
    elif name == 'pause':
        skip = {58, 83, 93}
    elif name.startswith('skip-'):
        skip = {int(name.split('-')[1])}
    else:
        ensure(name == 'forward', 'Unknown trial')
    ensure(skip <= ids, 'Missing interruption')
    return ids-skip, skip, -1 if name == 'back' else 1


def sample(tmp, ref, trial, tools):
    start, name, bframes = trial
    mixed, _, donor = recipe(name)
    pictures = list(ref)
    truth = [[i] for i in range(m.N)]
    for i in mixed:
        pictures[i] = m.mix(ref[i], ref[i+donor], 12)
        ensure(pictures[i] != ref[i], 'Invisible edit')
        truth[i].append(i+donor)
    a, b = tmp/'a.mkv', tmp/'b.mkv'
    m.encode(ref, m.CLOCK, a, 'identity')
    if bframes == 3:
        m.encode(pictures, m.CLOCK, b, 'avc')
    else:
        ensure(bframes == 0, 'Unsupported encoder recipe')
        m.ff(*m.raw_input(m.CLOCK), '-an', '-fps_mode', 'passthrough', '-threads', '1',
             '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '24',
             '-x264-params', 'keyint=30:scenecut=0:bframes=0:threads=1', b,
             data=b''.join(pictures))
    raw = [m.decode(p, m.N) for p in (a, b)]
    ensure(raw[0] == ref, 'Reference changed')
    result = execute(tools, [a, b], raw, tmp, truth)
    return dict(title='news', start=start, trial=name, bframes=bframes,
                decoded=[sha256(b''.join(x)).hexdigest() for x in raw],
                edited=sorted(mixed), result=result)


def generate(args):
    tools = [(args.build/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    hashes = [m.sha(tool) for tool in tools]
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(root, floor)
    source = bench.BY_ID['news']
    ensure(source['track'] == 'core' and source['split'] == 'evaluation', 'Unexpected source')
    frames = m.decode(m.source(source, args.cache, root, True, floor), 2*m.N, True)
    with args.out.open('x') as out:
        for trial in cases():
            m.room(root, floor)
            ref = frames[trial[0]:trial[0]+m.N]
            ensure(len(set(ref)) == m.N, 'Repeated source frame')
            with TemporaryDirectory(dir=root) as tmp:
                row = sample(Path(tmp), ref, trial, tools)
            row['build'] = hashes
            print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
    ensure(hashes == [m.sha(tool) for tool in tools], 'Build changed during replay')


def validate(row, trial):
    ensure(row['title'] == 'news' and (row['start'], row['trial'], row['bframes']) == trial,
           'Changed trial')
    mixed, skip, _ = recipe(trial[1])
    ensure(row['edited'] == sorted(mixed), 'Changed targets')
    item = row['result']
    kept = positions(item['pairs'])
    vetoes = positions(item['removed'])
    ensure(not (kept & vetoes), 'Veto emitted')
    scores = dict(eligible=m.N-len(mixed), correct=len(kept-mixed), accepted=len(kept),
                  mixed=len(mixed), mixed_accepted=len(kept & mixed), wrong_time=0)
    ensure(all(item['stats'][k] == v for k, v in scores.items()), 'Score mismatch')
    return kept, vetoes, mixed, skip


def verify(rows, baseline):
    totals = {}
    references = {}
    for trial, row, old in zip(cases(), rows, baseline, strict=True):
        start, name, bframes = trial
        kept, blocked, mixed, skip = validate(row, trial)
        before, _, _, _ = validate(old, trial)
        ensure(row['decoded'] == old['decoded'], 'Changed decoded pixels')
        ensure(references.setdefault(start, row['decoded'][0]) == row['decoded'][0],
               'Reference drift')
        ensure(row['build'] == rows[0]['build'] and old['build'] == baseline[0]['build'],
               'Mixed builds')
        label = 'single' if name.startswith('skip-') else f'{start}-{name}-b{bframes}'
        count = totals.setdefault(label, Counter())
        count.update(cases=1, correct=len(kept-mixed), eligible=m.N-len(mixed),
                     accepted=len(kept), blends=len(kept & mixed), clean_vetoes=len(blocked-mixed),
                     skips=len(skip), skips_kept=len(skip & kept), skips_vetoed=len(skip & blocked),
                     **compare(before, kept, mixed))
    total = Counter()
    for counts in totals.values():
        total.update(counts)
    totals['total'] = total
    return totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cache', 'build', 'out', 'check', 'baseline'):
        p.add_argument('--'+key, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.check:
        if args.build or args.cache or args.out:
            p.error('--check reads a saved run only')
    elif not (args.build and args.cache and args.out and args.floor_gib >= 0):
        p.error('Provide --build, --cache and --out with a nonnegative floor')
    baseline = lines(args.baseline) if args.baseline else None
    if baseline is not None:
        verify(baseline, baseline)
    if not args.check:
        generate(args)
    rows = lines(args.check or args.out)
    totals = verify(rows, rows if baseline is None else baseline)
    for label, counts in totals.items():
        print(label, dict(counts))
    ensure(not totals['total']['lost'] and not totals['total']['new_wrong'],
           'Lost correct match or new wrong acceptance')


if __name__ == '__main__':
    main()
