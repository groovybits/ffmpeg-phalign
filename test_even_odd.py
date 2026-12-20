"""Regression for false anchors in videos that share timing but no source frame.

Use the regular FFmpeg with libx264 and FFV1 on PATH. Pass a FrameAlign CLI
and the Rust-backed FFmpeg as arguments. See BLEND-GRID.md for build steps.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from test_sequence import encode, matches
from test_tail_context import cases, edit


def compare(cli, ff, frames, crf, parity):
    reference = frames[parity::2]
    ids = {bytes(image) for image in reference}
    assert len(ids) == len(reference) == 40
    expected = {(i, i) for i in range(40)}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ref = root/'reference.mkv'
        encode(ref, reference)
        for same, weight in [(True, 0), (False, 0), (False, 5), (False, 15)]:
            altered, _ = edit(frames, weight)
            candidate = altered[(parity if same else 1 - parity)::2]
            assert len(candidate) == 40
            assert len(ids.intersection(map(bytes, candidate))) == (40 if same else 0)
            path = root/f'candidate-{same}-{weight}.mkv'
            encode(path, candidate, crf)
            found = matches(cli, ff, ref, path, 40, 40)
            truth = expected if same else set()
            assert found == truth, (crf, parity, same, weight, sorted(found ^ truth))


def main():
    if not __debug__:
        raise SystemExit('Assertions must be enabled')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ff', type=Path)
    args = p.parse_args()
    seen = set()
    for group, name, source, _, crf in cases():
        if name.endswith('-turn') or (group == 'new' and crf != 31):
            continue
        assert name not in seen
        seen.add(name)
        for parity in (0, 1):
            compare(args.cli.resolve(strict=True), args.ff.resolve(strict=True), source, crf, parity)
        print(name, crf, '80/80 same-phase matches, zero pairs across six opposite-phase tests')
    assert seen == {'courtyard', 'weave', 'sorter', 'dials-straight', 'slats-straight'}


if __name__ == '__main__':
    main()
