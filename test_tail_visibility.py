"""Can an observer distinguish each generated edit from a clean transcode?"""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_tail_probe import decode, encode, targeted


def capture(src, q, ff):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'clip.mkv'
        grids, pts = encode(path, src, q, Fraction(30000, 1001))
        pictures = decode(path)
        second = subprocess.check_output([ff, '-nostdin', '-v', 'error', '-threads', '1',
                                          '-i', path, '-threads', '1', '-pix_fmt', 'yuv420p',
                                          '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'],
                                         timeout=30)
        assert len(src) == len(pictures) == len(grids) == len(pts)
        assert b''.join(pictures) == second
        return pictures, grids, pts


def differences(a, b):
    assert len(a) == len(b)
    changed = {}
    for j, (x, y) in enumerate(zip(a, b)):
        assert len(x) == len(y)
        if x != y:
            changed[j] = int(np.count_nonzero(np.frombuffer(x, 'u1') != np.frombuffer(y, 'u1')))
    return changed


def compare(ff):
    controls, lossless = {}, {}
    for name, case, src, dst, ids, q in targeted():
        if case == 'clean':
            continue
        clean = src[len(src)-len(dst):]
        if name not in controls:
            controls[name] = capture(clean, q, ff)
        reference, ref_grids, pts = controls[name]
        coded, grids, times = capture(dst, q, ff)
        assert times == pts
        before = differences(list(map(bytes, clean)), list(map(bytes, dst)))
        assert set(before) == {j for j, key in enumerate(ids) if key is None}
        # Re-encode every invisible edit and its control losslessly to isolate
        # where the edit disappeared relative to thumbnail generation.
        check = None
        if reference == coded:
            if name not in lossless:
                lossless[name] = capture(clean, 0, ff)
            a, u, p = lossless[name]
            b, v, t = capture(dst, 0, ff)
            assert p == t == pts
            assert b''.join(a) == clean.tobytes() and b''.join(b) == dst.tobytes()
            assert differences(a, b) == before
            check = dict(decoded=before, thumbnail=differences(u, v))
        yield dict(scene=name, case=case, crf=q, input=before, lossless=check,
                   control_sha256=sha256(b''.join(reference)).hexdigest(),
                   edited_sha256=sha256(b''.join(coded)).hexdigest(),
                   decoded=differences(reference, coded), thumbnail=differences(ref_grids, grids))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ff', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output file')
    rows = list(compare(args.ff.resolve()))
    assert len(rows) == 24
    with args.output.open('x') as f:
        json.dump(rows, f, indent=2)
        f.write('\n')
