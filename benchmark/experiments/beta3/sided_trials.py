# SPDX-License-Identifier: LGPL-2.1-or-later
"""Recheck interruptions and try four more AVC profiles on News and Crew."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import quiet_tiles as old
from quiet_tiles import bench, ensure, execute, lines, m, news, positions, delta

SAVED = HERE/'sided-trials.jsonl'
SETTINGS = ((28, 22, 3), (45, 26, 2), (32, 25, 1), (60, 27, 0))


def recipes():
    prior = lines(old.SAVED)
    old.verify(prior)
    for (spec, name), row in zip(old.recipes(), prior, strict=True):
        yield 'news', spec, name, row
    for title in ('crew', 'news'):
        for spec in SETTINGS:
            for name in ('forward', 'skip-63', 'skip-88', 'clean', 'back', 'shift'):
                yield title, spec, name, None


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    tools = {k: [(getattr(args, k)/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
             for k in ('v49', 'v50')}
    digests = {k: list(map(m.sha, v)) for k, v in tools.items()}
    ensure(all(a != b for a, b in zip(*digests.values())), 'Two distinct builds required')
    current = None
    with args.out.open('x') as stream:
        for title, spec, name, prior in recipes():
            m.room(root, floor)
            if current != title:
                source = bench.BY_ID[title]
                ensure(source['split'] == 'evaluation', 'Source changed')
                a = m.decode(m.source(source, args.cache, root, True, floor), m.N, True)
                current = title
            gop, crf, bf = spec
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
                row = dict(title=title, spec=spec, trial=name, edited=sorted(edits),
                           skipped=sorted(skips), decoded=[sha256(b''.join(x)).hexdigest() for x in raw])
                if prior:
                    ensure(row['decoded'] == prior['decoded'], 'Changed control')
                    row['v49'] = prior['v49']
                else:
                    row['v49'] = execute(tools['v49'], files, raw, job, truth)
                row['v50'] = execute(tools['v50'], files, raw, job, truth)
                print(json.dumps(row, separators=(',', ':')), file=stream, flush=True)
    ensure(digests == {k: list(map(m.sha, v)) for k, v in tools.items()}, 'Build changed')


def verify(rows):
    groups, refs = {}, {}
    for row, (title, spec, name, prior) in zip(rows, recipes(), strict=True):
        edits, skipped, _ = news.recipe(name)
        ensure((row['title'], tuple(row['spec']), row['trial'], row['edited'], row['skipped']) ==
               (title, spec, name, sorted(edits), sorted(skipped)), 'Incorrect recipe')
        ensure(refs.setdefault(title, row['decoded'][0]) == row['decoded'][0], 'Changed input')
        if prior:
            ensure(row['decoded'] == prior['decoded'] and row['v49'] == prior['v49'],
                   'Changed control')
        change = delta(row['v49'], row['v50'], sorted(edits))
        change.update(skips=len(skipped), kept=len(skipped & positions(row['v50']['pairs'])),
                      vetoed=len(skipped & positions(row['v50']['removed'])))
        group = 'earlier' if prior else title
        groups.setdefault(group, Counter()).update(change)
    return groups


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('v49', 'v50', 'cache', 'out', 'check'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.v49 and args.v50 and args.cache and not args.check and args.floor_gib >= 0,
               'Missing inputs')
        generate(args)
    elif args.v49 or args.v50 or args.cache:
        p.error('--out required for new measurements')
    rows = lines(args.out or args.check or SAVED)
    for group, totals in verify(rows).items():
        print(group, dict(totals))
    if (args.out or args.check) and SAVED.exists():
        ensure(lines(SAVED) == rows, 'Changed delivery')
