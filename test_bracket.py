"""Stress small changes enclosed by clear pictures, including a hidden edit."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import numpy as np
from test_context import judge, scenarios
from test_paired_zoom import encode
from test_detail import H, W, COUNT


def signals():
    y, x = np.indices((H, W), dtype=float)
    base = 120+34*np.sin(x/16)+21*np.sin(y/9)+16*np.cos((x-y)/33)
    gray = np.full(W*H//2, 128, np.uint8)
    out = []
    for i in range(COUNT):
        a = base.copy()
        if i % 9 == 0 or i == COUNT-1:
            a += 35*np.sin(x/24+i*.21)+19*np.sin(y/21-i*.39)
        # A small moving marker. Encode every frame through the normal codec.
        a += 38*np.exp(-((x-25-2.3*i)/7)**2-((y-75-11*np.sin(i*.38))/7)**2)
        out.append(np.r_[np.round(a).clip(16, 235).astype('uint8').ravel(), gray])
    return np.array(out)


def run(cli, ff, root):
    frames = signals()
    index = {f.tobytes(): i for i, f in enumerate(frames)}
    assert len(index) == len(frames)
    for case, left, right, labels in scenarios(frames):
        ref = {index[f.tobytes()]: i for i, f in enumerate(left)}
        assert [index.get(f.tobytes()) for f in right] == labels
        counts = Counter(labels)
        truth = {(ref[key], j) for j, key in enumerate(labels)
                 if key in ref and counts[key] == 1}
        a = root/f'{case}.mkv'
        encode(a, left)
        for crf in (18, 27, 36):
            b = root/f'{case}-{crf}.mkv'
            encode(b, right, crf)
            row = dict(case=case, eligible=len(truth), crf=crf,
                       **judge(cli, ff, a, b, truth, labels))
            print(case, crf, row['context'], row['gained'], row['new_wrong'], flush=True)
            yield row


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ffmpeg', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error('Choose a new report path')
    with TemporaryDirectory() as folder:
        rows = list(run(args.cli.resolve(strict=True), args.ffmpeg.resolve(strict=True), Path(folder)))
    with args.out.open('x') as out:
        json.dump(rows, out, indent=2)
        out.write('\n')
