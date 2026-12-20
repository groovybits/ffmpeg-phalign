"""A short pause may separate two blends. Verify both input orders and interfaces.

Provide CLI, Rust-backed FFmpeg and a fresh JSON output path. Use --check
with the saved baseline to compare every accepted pair and restart error.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_tail_context import N, edit, encode, matches, tail_scenes, write


def rows(cli, ff):
    for name in ('dials', 'slats'):
        source = tail_scenes.scene(name, False)
        original = set(map(bytes, source))
        assert len(original) == N
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = root/'ref.mkv'
            encode(ref, source)
            for first in (71, 72):
                for length in (1, 4):
                    ix = np.arange(first, first + length)
                    for percent in (5, 10, 15):
                        edited, mask = edit(source, 15)
                        assert max(mask) == 68 and np.array_equal(edited[69:], source[69:])
                        y = source[ix].astype(int) * (100-percent)
                        y += source[ix-1].astype(int) * percent
                        edited[ix] = ((y + 50)//100).astype(np.uint8)
                        assert original.isdisjoint(set(map(bytes, edited[ix])))
                        truth = {(i, i) for i in range(N) if i not in mask and i not in ix}
                        path = root/f'clip-{first}-{length}-{percent}.mkv'
                        write(path, edited, 31, True)
                        pairs = matches(cli, ff, ref, path, N, N)
                        yield dict(scene=name, percent=percent, first=first, length=length,
                                   eligible=len(truth), correct=len(pairs & truth),
                                   wrong=len(pairs - truth),
                                   restart_wrong=sum(j in ix for i, j in pairs),
                                   pairs=sorted([i, j] for i, j in pairs))


def main():
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ffmpeg', 'report'):
        p.add_argument(key, type=Path)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    if not args.check and args.report.exists():
        p.error('Choose a fresh output path')
    data = list(rows(args.cli.resolve(strict=True), args.ffmpeg.resolve(strict=True)))
    assert len(data) == 24
    totals = {k:sum(r[k] for r in data) for k in ('eligible', 'correct', 'wrong', 'restart_wrong')}
    report = dict(totals=totals, rows=data)
    if args.check:
        assert json.loads(args.report.read_text()) == report, 'Result changed'
    else:
        with args.report.open('x') as out:
            json.dump(report, out, indent=2)
            out.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
