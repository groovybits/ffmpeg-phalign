"""Replay each distinct whole-clip equality case against both Rust front ends.

Pass the JSON produced by test_alias.py, both Rust CLIs and a new output
filename. Set RESIDUAL_FF and RESIDUAL_PAUSE_FF as shown in RESIDUAL.md.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from test_residual import both_maps, decode, edit, encode, tail_scenes, write, Y


def replay(args):
    records = json.loads(args.equality.read_text())
    rows = {r['source_sha256']:r for r in records['rows'] if not r['clip_changed_yuv']}
    assert len(rows) == records['totals']['unique_identical_clip'] > 0
    for key, r in rows.items():
        i = r['i']
        source = tail_scenes.scene(r['scene'], False)
        control, mask = edit(source, 15)
        assert i not in mask
        altered = control.copy()
        k = round(r['fraction'] * 100000)
        v = (100000-k)*source[i].astype(int) + k*source[i+r['step']].astype(int)
        altered[i] = (v+50000)//100000
        assert sha256(altered).hexdigest() == key
        assert np.count_nonzero(altered[i,:Y] != control[i,:Y]) == r['source_changed_y'] > 0

        with TemporaryDirectory() as directory:
            ref, a, b = [Path(directory)/p for p in ('ref.mkv','a.mkv','b.mkv')]
            encode(ref, source)
            write(a, control, 31, True)
            write(b, altered, 31, True)
            baseline = decode(a)
            assert sha256(baseline).hexdigest() == r['control_sha256']
            assert np.array_equal(baseline, decode(b))
            before, after = both_maps(args.baseline, args.candidate, ref, a)
            assert (before, after) == both_maps(args.baseline, args.candidate, ref, b)
        yield dict(source_sha256=key, scene=r['scene'], position=i,
                   released_accepts=(i,i) in before, pause_accepts=(i,i) in after,
                   released_pairs=len(before), pause_pairs=len(after))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('equality', 'baseline', 'candidate', 'report'):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh report path')
    if not all(os.environ.get(k) for k in ('RESIDUAL_FF', 'RESIDUAL_PAUSE_FF')):
        p.error('Set both FFmpeg executable paths')
    rows = list(replay(args))
    totals = Counter(identical_maps=len(rows))
    for r in rows:
        for version in ('released', 'pause'):
            totals[version+'_accepts'] += int(r[version+'_accepts'])
    with args.report.open('x') as out:
        json.dump(dict(totals=totals, rows=rows), out, indent=2)
        out.write('\n')
    print(dict(totals))


if __name__ == '__main__':
    main()
