# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test two proposed clean-frame overrides on v48 vetoes. Never change a matcher decision."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pool_probes import edits, ensure, execute, lines, m, reference

FOLLOWERS = [i+1 for i in edits('later', 12)]
TARGETS = ((36, 26, 0, (25, 55, 70, 90)), (24, 27, 0, (35,)), (40, 25, 0, (25,)))
STRESS = ((28, 26, 0), (64, 28, 0), (30, 25, 3), (25, 23, 0), (18, 29, 0), (48, 25, 0))


def trials():
    for gop, crf, bf, ids in TARGETS:
        for position in (None, *ids):
            yield 'pilot', (gop, crf, bf), ([] if position is None else [position]), 1
    for spec in STRESS:
        for step, start, weight in ((1, 0, 0), (1, 0, 1), (2, 1, 1), (2, 0, 1),
                                    (3, 0, 1), (1, 0, 3), (1, 0, 6)):
            yield 'challenge', spec, FOLLOWERS[start::step] if weight else [], weight


def measure(raw):
    # This experiment is given a clean reference deck and the known cadence.
    a, b = np.frombuffer(b''.join(raw[0]+raw[1]), np.uint8).reshape(2, m.N, 216, 256)[:, :, :144]

    def sample(indices):
        delta = a[indices-1].astype(float) - a[indices]
        residual = b[indices].astype(float) - a[indices]

        def fit(x, y):
            power = (x*x).sum(axis=(1, 2))
            # Empty contrast bands contribute zero, including on low-motion
            # off-phase pictures. They do not establish a negative projection.
            return (x*y).sum(axis=(1, 2)) / np.maximum(power, 1.e-6)

        rounded = np.floor((delta + 50) / 100)
        step = rounded - fit(delta, rounded)[:, None, None] * delta
        return np.stack([fit(step, residual),
                         fit(delta * (abs(delta) >= 48), residual),
                         fit(delta * (abs(delta) >= 64), residual)], axis=1)

    ix = np.asarray(FOLLOWERS)
    response = sample(ix) - np.mean([sample(ix+k) for k in (-3, -2, 2, 3)], axis=0)
    return np.round(response, 8).tolist()


def encode(tmp, a, spec, reverse, weight):
    gop, crf, bf = spec
    truth = [[i] for i in range(m.N)]
    b = list(a)
    for j in FOLLOWERS:
        b[j-1] = m.mix(a[j-1], a[j], 12)
        truth[j-1].append(j)
        if j in reverse:
            b[j] = m.mix(a[j], a[j-1], weight)
            ensure(b[j] != a[j], 'Invisible reverse edit')
            truth[j].append(j-1)
    files = [tmp/'ref.mkv', tmp/'test.mkv']
    m.encode(a, m.CLOCK, files[0], 'identity')
    m.ff(*m.raw_input(m.CLOCK), '-an', '-threads', '1', '-c:v', 'libx264',
         '-preset', 'veryfast', '-crf', str(crf), '-x264-params',
         f'keyint={gop}:scenecut=0:bframes={bf}:threads=1', files[1], data=b''.join(b))
    raw = [m.decode(path, m.N) for path in files]
    ensure(raw[0] == a, 'Reference changed')
    return files, raw, truth


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    tools = [(args.build / name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    digests = [m.sha(p) for p in tools]
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    with args.out.open('x') as output:
        for group, spec, reverse, weight in trials():
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as d:
                tmp = Path(d)
                files, raw, truth = encode(tmp, a, spec, reverse, weight)
                result = execute(tools, files, raw, tmp, truth)
                record = dict(group=group, spec=spec, reverse=reverse, weight=weight,
                              decoded=[sha256(b''.join(deck)).hexdigest() for deck in raw],
                              result=result, signal=measure(raw))
                print(json.dumps(record, separators=(',', ':')), file=output, flush=True)
    ensure(digests == [m.sha(p) for p in tools], 'Build changed')


def verify(records):
    from joint_probes import delta, positions
    counts = Counter()
    for row, (group, spec, reverse, weight) in zip(records, trials(), strict=True):
        ensure((row['group'], tuple(row['spec']), row['reverse'], row['weight']) ==
               (group, spec, reverse, weight), 'Wrong trial')
        result = row['result']
        delta(result, result, [i-1 for i in FOLLOWERS] + reverse)
        vetoes = positions(result['removed'])
        counts[group, 'deliveries'] += 1
        for j, (step, mid, high) in zip(FOLLOWERS, row['signal'], strict=True):
            if j not in vetoes:
                continue
            status = 'false' if j in reverse else 'clean'
            counts[group, 'vetoed', status] += 1
            for name, limit in (('loose', 0), ('strict', -0.005)):
                if step < -1 and max(mid, high) < limit:
                    counts[group, name, status] += 1
                    if status == 'false':
                        print(name, 'would admit a blend', group, spec, weight, j)
    for group in ('pilot', 'challenge'):
        print(group, counts[group, 'deliveries'], 'deliveries')
        for name in ('vetoed', 'loose', 'strict'):
            print(name, 'clean', counts[group, name, 'clean'], 'blended', counts[group, name, 'false'])
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'cache', 'build', 'check'):
        parser.add_argument('--'+name, type=Path)
    parser.add_argument('--floor-gib', type=int, default=16)
    args = parser.parse_args()
    saved = HERE / 'v48-followers.jsonl'
    if args.out:
        ensure(args.cache and args.build and not args.check and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    records = lines(args.out or args.check or saved)
    if (args.out or args.check) and saved.exists():
        ensure(records == lines(saved), 'Changed results')
    verify(records)
