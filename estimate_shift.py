"""Measure signed time projection on a known window, independently of the matcher."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import json
import numpy as np
from test_detail import challenge
from test_paired_zoom import encode


def read(path):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-nostdin', '-threads', '1',
                                   '-filter_threads', '1', '-i', path, '-vf',
                                   'scale=32:32:flags=area,format=gray', '-threads', '1',
                                   '-f', 'rawvideo', '-'], timeout=60)
    return np.frombuffer(raw, np.uint8).reshape(-1, 16, 2, 16, 2).mean((2, 4)).reshape(-1, 256)


def estimate(a, b):
    motion = (a[2:] + b[2:] - a[:-2] - b[:-2])/4
    error = b[1:-1] - a[1:-1]
    motion -= motion.mean(1, keepdims=True)
    error -= error.mean(1, keepdims=True)
    vv = (motion*motion).mean(1)
    vr = (motion*error).mean(1)
    return vr / np.maximum(1, vv)


def run(folder):
    src = challenge('zoom')
    ref = folder/'ref.mkv'
    encode(ref, src)
    a = read(ref)
    for crf in (27, 39):
        for signed in (-15, 0, 5, 10, 15, 20, 30):
            ids = np.arange(29, 52)
            shifted = ids + (1 if signed > 0 else -1)
            weight = abs(signed)
            target = src.copy()
            target[ids] = (src[ids].astype('int32')*(100-weight)
                           + src[shifted].astype('int32')*weight + 50)//100
            path = folder/f'{crf}-{signed}.mkv'
            encode(path, target, crf)
            b = read(path)
            shift = estimate(a, b)
            assert np.allclose(shift, -estimate(b, a))
            # Score only the interior data. The derivative uses both neighbors.
            values = shift[ids[1:-1]-1]
            q = np.percentile(values, [10, 50, 90])
            yield dict(crf=crf, next_percent=signed, median=float(q[1]),
                       p10=float(q[0]), p90=float(q[2]), count=len(values))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new output file')
    with TemporaryDirectory() as root:
        rows = list(run(Path(root)))
    with args.output.open('x') as out:
        json.dump(rows, out, indent=2)
        out.write('\n')
    for row in rows:
        print(row['crf'], row['next_percent'], *(round(row[k], 3) for k in ('p10','median','p90')))
