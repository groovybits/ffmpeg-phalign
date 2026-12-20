"""Compare unaltered tails against additional one-picture blends after x264.

Generate all clips locally. Use a fresh JSON path. Requires test_residual.py
and its dependencies. Count exact decoded sample differences, no tolerance.
"""
import argparse
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from test_residual import Y, decode, edit, tail_scenes, write


def decoded(frames):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'video.mkv'
        write(path, frames, 31, True)
        return decode(path)


def pairs():
    for name in ('dials', 'slats'):
        src = tail_scenes.scene(name, False)
        start, _ = edit(src, 15)
        clean = decoded(start)
        for i in (71, 72):
            for step in (-1, 1):
                # Narrowest representable edit at one part per 100,000.
                diff = src[i+step,:Y].astype(int) - src[i,:Y]
                lo = min(50000 // (-int(diff.min())) + 1,
                         (50000 + int(diff.max()) - 1) // int(diff.max()))
                weights = {100*k for k in (4,5,6,7,8,9,11,13,15,18)}
                if step == -1:
                    weights.update(1000*k for k in (1,2,3,4,6,8))
                weights.add(lo)
                for w in sorted(weights):
                    yield name, src, start, clean, i, step, w


def compare(params):
    name, src, start, clean, i, step, weight = params
    pixels = start.copy()
    mixed = (100000-weight)*src[i].astype(int) + weight*src[i+step].astype(int)
    pixels[i] = (mixed+50000)//100000
    changed = int(np.count_nonzero(pixels[i,:Y] != start[i,:Y]))
    if not changed:
        return None
    assert bytes(pixels[i]) not in set(map(bytes,src))
    clip = decoded(pixels)
    def count(left, right):
        return int(np.count_nonzero(left != right))
    return dict(scene=name,i=i,step=step,fraction=weight/100000,
                source_sha256=sha256(pixels).hexdigest(),
                control_sha256=sha256(clean).hexdigest(),
                decoded_sha256=sha256(clip).hexdigest(),
                source_changed_y=changed, decoded_changed_y=count(clean[i,:Y],clip[i,:Y]),
                decoded_changed_yuv=count(clean[i],clip[i]),
                triplet_changed_y=count(clean[i-1:i+2,:Y],clip[i-1:i+2,:Y]),
                clip_changed_yuv=count(clean,clip))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh path')
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(filter(None,pool.map(compare,pairs())))
    totals = dict(edits=len(rows))
    for key in ('decoded_changed_y','decoded_changed_yuv','triplet_changed_y','clip_changed_yuv'):
        totals[key.replace('_changed_', '_identical_')] = sum(r[key] == 0 for r in rows)
    def unique(collection):
        return len({r['source_sha256'] for r in collection})
    totals['unique_edits'] = unique(rows)
    totals['unique_identical_center'] = unique(r for r in rows if not r['decoded_changed_yuv'])
    totals['unique_identical_clip'] = unique(r for r in rows if not r['clip_changed_yuv'])
    for r in rows:
        assert (r['control_sha256'] == r['decoded_sha256']) == (r['clip_changed_yuv'] == 0)
    with args.report.open('x') as out:
        json.dump(dict(totals=totals,rows=rows),out,indent=2)
        out.write('\n')
    print(json.dumps(totals,indent=2))


if __name__ == '__main__':
    main()
