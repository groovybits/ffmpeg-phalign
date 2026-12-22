# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replace one decoded picture in the vicinity of a clean Mobile target."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import side_residuals as experiment
from isolated_donors import (FORWARD, decode, elementary, ensure, execute, limits,
                             lines, m, positions, reference)

SAVED = HERE/'adjacent-swap.jsonl'
MODES = ('previous', 'center', 'following', 'delivery')


def comparisons():
    records = lines(experiment.SAVED)
    experiment.verify(records)
    omitted = {(tuple(r['spec']), r['i']): r['decoded'] for r in records if r['trial'] == 'skip'}
    baseline = {}
    for kind, row in lines(HERE/'v50-probes.jsonl'):
        if kind not in ('gop', 'challenge') or row['title'] != 'mobile':
            continue
        if row.get('edits', row.get('edited')) != FORWARD:
            continue
        spec = tuple(row.get('spec', [])) or (row['period'], row['crf'], row['bframes'])
        ensure(spec not in baseline, 'Duplicate control')
        baseline[spec] = row
    for item in limits.targets():
        spec, i = tuple(item['spec']), item['target']
        row = baseline[spec]
        result = row['v50']
        ensure(row['decoded'] == item['decoded'] and i in positions(result['removed'])
               and i not in FORWARD and i-1 in FORWARD, 'Unexpected control')
        yield spec, i, row['decoded'], omitted[spec, i], result


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    build = [(args.build/k).resolve(strict=True) for k in ('framealign', 'ffmpeg')]
    hashes = list(map(m.sha, build))
    m.room(root, floor)
    frames = reference('mobile', args.cache, root, floor)
    a = b''.join(frames)
    full = experiment.assemble(frames, FORWARD)
    latest = None
    measured = {}
    with TemporaryDirectory(dir=root) as folder, args.out.open('x') as output:
        ref = Path(folder)/'reference.mkv'
        m.encode(frames, m.CLOCK, ref, 'identity')
        ensure(m.decode(ref, m.N) == frames, 'Reference transfer failed')
        for spec, i, digests, omitted, baseline in comparisons():
            m.room(root, floor)
            if latest != spec:
                control = decode(elementary(full, spec))
                latest = spec
            ensure([sha256(a).hexdigest(), sha256(control).hexdigest()] == digests,
                   'Changed base delivery')
            measured[digests[1]] = baseline
            skip = full.copy()
            skip[i-1] = frames[i-1]
            alt = decode(elementary(skip, spec))
            ensure(sha256(alt).hexdigest() == omitted, 'Changed omission')
            for k, mode in enumerate(MODES):
                m.room(root, floor)
                if mode == 'delivery':
                    b = alt
                else:
                    b = control.copy()
                    j = i-1+k
                    b[j] = alt[j]
                    ensure((b != control).any(axis=1).sum() <= 1, 'Multiple changes')
                digest = sha256(b).hexdigest()
                if digest in measured:
                    match = measured[digest]
                    row = dict(spec=spec, i=i, mode=mode, decoded=digest,
                               pairs=match['pairs'], removed=match['removed'])
                    print(json.dumps(row, separators=(',', ':')), file=output, flush=True)
                    continue
                raw = m.chunks(b.tobytes(), m.N)
                with TemporaryDirectory(dir=folder) as tmp:
                    job = Path(tmp)
                    other = job/'test.mkv'
                    m.encode(raw, m.CLOCK, other, 'identity')
                    ensure(m.decode(other, m.N) == raw, 'Lossless transfer failed')
                    # Only the pre-screen and retained coordinates are used.
                    result = execute(build, [ref, other], [frames, raw], job,
                                     [[k] for k in range(m.N)])
                    measured[digest] = result
                    row = dict(spec=spec, i=i, mode=mode, decoded=digest,
                               pairs=result['pairs'], removed=result['removed'])
                    print(json.dumps(row, separators=(',', ':')), file=output, flush=True)
    ensure(hashes == list(map(m.sha, build)), 'Build changed')


def verify(rows):
    it = iter(rows)
    known = {}
    counts = {m: Counter() for m in MODES}
    for spec, i, digests, omitted, baseline in comparisons():
        old = positions(baseline['pairs'])
        seen = old | positions(baseline['removed'])
        for mode in MODES:
            row = next(it, None)
            ensure(row is not None and (tuple(row['spec']), row['i'], row['mode']) ==
                   (spec, i, mode), 'Incorrect control')
            digest = row['decoded']
            ensure(len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest)
                   and (mode != 'delivery' or digest == omitted),
                   'Invalid swap digest')
            known[digests[1]] = (baseline['pairs'], baseline['removed'])
            maps = row['pairs'], row['removed']
            ensure(known.setdefault(digest, maps) == maps, 'Identical pixels changed decisions')
            keep, blocked = positions(row['pairs']), positions(row['removed'])
            ensure(not keep & blocked, 'Pair both kept and blocked')
            # The preceding real blend stays in the center-only and following-only trials.
            edited = set(FORWARD)
            if mode in ('previous', 'delivery'):
                edited.remove(i-1)
            new_other = (keep-old)-{i, i-1}
            new_blend = bool(new_other & edited)
            lost_clean = bool((old-keep)-edited-{i-1})
            counts[mode].update(with_new_blend=int(new_blend), with_lost_clean=int(lost_clean),
                                kept_with_new_blend=int(i in keep and new_blend),
                                kept_with_lost_clean=int(i in keep and lost_clean))
            counts[mode].update(trials=1, identical=int(digest == digests[1]), kept=int(i in keep), blocked=int(i in blocked),
                                absent=int(i not in keep | blocked), same_map=int(keep | blocked == seen),
                                new_edits=len(new_other & edited), lost_other=len((old-keep)-edited-{i-1}),
                                changed_elsewhere=int(bool((keep ^ old)-{i-1, i})))
    ensure(next(it, None) is None, 'Extra trial')
    return counts


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('build', 'cache', 'out'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.build and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    rows = lines(args.out or SAVED)
    for group, counts in verify(rows).items():
        print(group, dict(counts))
    if args.out and SAVED.exists():
        ensure(rows == lines(SAVED), 'Different maps')
