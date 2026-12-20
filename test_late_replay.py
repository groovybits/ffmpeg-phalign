"""Show why matching a prefix cannot guarantee uniqueness in a longer input."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import sequence_scenes as scenes
from test_paired_zoom import encode
from test_sequence import matches


def main():
    if not __debug__:
        raise SystemExit('Enable assertions for verification')
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('cli', type=Path)
    parser.add_argument('ff', type=Path)
    args = parser.parse_args()

    # The first 80 pictures are identical. Withhold the replay until after
    # the two programs have diverged for another 80 pictures.
    shared = scenes.render('bindery')
    other = scenes.render('reedbed')
    tail = scenes._filler()[340:500]
    a = np.concatenate([shared, tail])
    b = np.concatenate([shared, other, shared])
    assert len(a) == len(b) == 240
    identities = {bytes(frame) for frame in shared}
    assert len(identities) == 80
    assert identities.isdisjoint(bytes(f) for f in np.concatenate([tail, other]))

    initial = {(i, i) for i in range(80)}
    with TemporaryDirectory() as tmp:
        for n in (80, 144, 240):
            left, right = [Path(tmp) / f'{label}-{n}.mkv' for label in ('left', 'right')]
            encode(left, a[:n])
            encode(right, b[:n])
            pairs = matches(args.cli.resolve(), args.ff.resolve(), left, right, n, n)
            print(f'{n} input pictures per side, {len(pairs)} accepted pairs')
            # At 144, even the last shared picture has 64 successors.
            # The full candidate still invalidates all earlier identities.
            assert pairs == (initial if n < 240 else set())


if __name__ == '__main__':
    main()
