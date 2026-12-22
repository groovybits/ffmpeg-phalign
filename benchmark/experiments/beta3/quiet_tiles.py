# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test independently omitted News blends under different AVC prediction structures."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import news_neighbors as news
from news_neighbors import bench, ensure, execute, lines, m
from joint_probes import delta, positions

SAVED = HERE/'quiet-tiles.jsonl'
SETTINGS = ((20, 24, 3), (24, 22, 2), (50, 26, 3), (36, 25, 0),
            (17, 24, 3), (26, 23, 2), (34, 25, 3), (54, 24, 1))


def recipes():
    for spec in SETTINGS:
        for name in ('clean', 'forward', 'pause', 'skip-78', 'skip-88', 'back'):
            yield spec, name


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    tools = {k: [(getattr(args, k)/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
             for k in ('v48', 'v49')}
    ensure(tools['v48'] != tools['v49'], 'Distinct builds required')
    digests = {k: list(map(m.sha, v)) for k, v in tools.items()}
    source = bench.BY_ID['news']
    ensure(source['split'] == 'evaluation', 'Source has changed')
    m.room(root, floor)
    a = m.decode(m.source(source, args.cache, root, True, floor), m.N, True)
    with args.out.open('x') as stream:
        for spec, name in recipes():
            gop, crf, bf = spec
            m.room(root, floor)
            edits, skips, offset = news.recipe(name)
            trial = list(a)
            truth = [[i] for i in range(m.N)]
            for i in edits:
                trial[i] = m.mix(a[i], a[i+offset], 12)
                ensure(trial[i] != a[i], 'Invisible edit')
                truth[i].append(i+offset)
            with TemporaryDirectory(dir=root) as tmp:
                job = Path(tmp)
                files = [job/'a.mkv', job/'b.mkv']
                m.encode(a, m.CLOCK, files[0], 'identity')
                m.ff(*m.raw_input(m.CLOCK), '-an', '-threads', '1', '-c:v', 'libx264',
                     '-preset', 'veryfast', '-crf', str(crf), '-x264-params',
                     f'keyint={gop}:scenecut=0:bframes={bf}:threads=1', files[1], data=b''.join(trial))
                raw = [m.decode(f, m.N) for f in files]
                ensure(raw[0] == a, 'Reference changed')
                row = dict(spec=spec, trial=name, edited=sorted(edits), skipped=sorted(skips),
                           decoded=[sha256(b''.join(x)).hexdigest() for x in raw])
                for label, pair in tools.items():
                    row[label] = execute(pair, files, raw, job, truth)
                print(json.dumps(row, separators=(',', ':')), file=stream, flush=True)
    ensure(digests == {k: list(map(m.sha, v)) for k, v in tools.items()}, 'Build changed')


def verify(rows):
    groups = {}
    for row, (spec, name) in zip(rows, recipes(), strict=True):
        edits, skipped, _ = news.recipe(name)
        ensure((tuple(row['spec']), row['trial'], row['edited'], row['skipped']) ==
               (spec, name, sorted(edits), sorted(skipped)), 'Incorrect trial')
        ensure(row['decoded'][0] == rows[0]['decoded'][0], 'Reference changed')
        before, after = row['v48'], row['v49']
        change = delta(before, after, sorted(edits))
        change.update(skips=len(skipped), kept=len(skipped & positions(after['pairs'])),
                      skipped_vetoes=len(skipped & positions(after['removed'])))
        for group in ('all', 'pilot' if spec in SETTINGS[:4] else 'further', spec):
            groups.setdefault(group, Counter()).update(change)
    return groups


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('v48', 'v49', 'out', 'cache', 'check'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.v48 and args.v49 and args.cache and not args.check and args.floor_gib >= 0,
               'Missing inputs')
        generate(args)
    elif args.v48 or args.v49 or args.cache:
        p.error('--out required for a fresh run')
    rows = lines(args.out or args.check or SAVED)
    for group, totals in verify(rows).items():
        print(group, dict(totals))
    if (args.out or args.check) and SAVED.exists():
        ensure(lines(SAVED) == rows, 'Control changed')
