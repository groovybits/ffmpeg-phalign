"""Negative control for disjoint brightness ramps bounded by real matches."""
from pathlib import Path
import argparse
import subprocess
from tempfile import TemporaryDirectory
import numpy as np
import test_detail as fixture


def check(cli, ff):
    x, y = np.indices((32, 32))
    with TemporaryDirectory() as directory:
        paths = []
        for delta in (0, 1):
            frames = []
            for i in range(10):
                plane = (20+(13*x+7*y+4*i) % 190 if i in (0, 9)
                         else 40+(4*x+y+3*x*y) % 85+2*i+delta)
                frames.append(np.concatenate([plane.ravel(), np.full(512, 128)]).astype('uint8'))
            path = Path(directory)/f'ramp-{delta}.mkv'
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'rawvideo',
                            '-s', '32x32', '-pix_fmt', 'yuv420p', '-r', '24', '-i', '-',
                            '-c:v', 'ffv1', '-threads', '1', path], check=True,
                           input=np.array(frames).tobytes(), timeout=60)
            paths.append(path)
        fixture.OPTIONS['context'] = [*fixture.OPTIONS['combined'], '--context']
        for a, b in (paths, paths[::-1]):
            for mode in ('combined','context'):
                report = fixture.match(cli, fixture.OPTIONS[mode], a, b)
                fixture.check_filter(ff, mode, a, b, report)
                pairs = [(i, j) for i, j, _ in report['pairs']]
                print(mode, pairs)
                assert pairs == [(0, 0), (9, 9)]


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ffmpeg', type=Path)
    args = p.parse_args()
    check(args.cli.resolve(strict=True), args.ffmpeg.resolve(strict=True))
