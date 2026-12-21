# SPDX-License-Identifier: LGPL-2.1-or-later
"""Can a temporal peak distinguish a stamped picture from its neighbors?"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from chroma_hints import challenges, controls, holdout, trial


def phases():
    """Keep each original stamp, move it exactly one frame later in phase three."""
    label, crf, left, right, ids, x, y, marks = next(
        case for case in holdout() if case[0] == 'pulse' and case[1] == 30)
    clean = left[ids]
    delayed = clean.copy()
    for j in marks:
        mask = clean[j] != right[j]
        delayed[j+1, mask] = right[j, mask]
    for gop in (None, 12, 1):
        for phase, frame_set, positions in [(2, right, marks),
                                            (3, delayed, {j+1 for j in marks})]:
            yield gop, (label + str(phase), crf, left, frame_set, ids, x, y, positions)


def fresh():
    """A low-motion arc on a new texture, with an independent six-frame cut."""
    from test_replays import moving
    rng = np.random.default_rng(186774)
    pcm = rng.integers(-10000, 10000, (96, 1600))
    src = moving(440212, 96)
    # Two thin crossing traces on a held, textured background, plus a shared
    # drifting graphic. Neither pulse position nor strength is used for detection.
    for i in range(12, 84):
        src[i] = src[11]
        y = src[i, :256*144].reshape(144, 256)
        r, c = 63+round(34*np.cos(i/11)), 20+3*(i-12)
        y[r:r+6, c:c+5] = 212
        y[130-r:134-r, c+1:c+6] = 18
    for i, row in enumerate(src):
        uv = row[256*144:].reshape(2, 72, 128)
        u = 78 + (i//3) % 9
        uv[0, 53:57, u:u+4] = 57
    assert len(set(map(bytes, src))) == len(src)
    ids = [i for i in range(len(src)) if not 45 <= i < 51]
    variants = [
        ('shared', set(), 0, 0),
        ('flash_cb', set(range(1, 90, 7)), 0, 216),
        ('flash_cr', set(range(4, 90, 7)), 1, 33),
        ('weak_cr', set(range(4, 90, 7)), 1, 86),
        ('run_cr', set(range(27, 60)), 1, 33),
    ]
    for crf in (28, 36):
        for gop in (None, 15):
            for label, marks, plane, value in variants:
                b = src[ids]
                for j in marks:
                    uv = b[j, 256*144:].reshape(2, 72, 128)
                    r, c = 16+j % 4, 18+(2*j) % 13
                    uv[plane, r:r+3, c:c+4] = value
                yield gop, (label, crf, src, b, ids, pcm, pcm[ids], marks)


def cases(group):
    if group == 'phase':
        yield from phases()
    elif group == 'fresh':
        yield from fresh()
    else:
        generate = {'controls': controls, 'curved': challenges, 'vertical': holdout}[group]
        for case in generate():
            yield None, case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=['controls', 'curved', 'vertical', 'phase', 'fresh'])
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    for gop, case in cases(args.group):
        result = trial(args, case, temporal=True, gop=gop, oracle=args.group in ('phase', 'fresh'))
        result.update(group=args.group, gop=gop)
        print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
