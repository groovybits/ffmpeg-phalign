# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exercise 4:5 cadence on public Xiph CIF clips, interpreted at 24 fps.

Run with the benchmark directory and the directory containing the cadence
run.py on PYTHONPATH. Supply --cache with manifest-verified Y4M files or pass
--download to fetch the two core inputs temporarily. No reserve content.
"""
import argparse
import json
from pathlib import Path
import tempfile

import bench
import media
import run

FLOOR = 13 * 2**30
SIZE = 352 * 288 * 3 // 2


def pixels(path, count, *vf):
    data = media.ff('-i', path, *vf, '-fps_mode', 'passthrough', '-threads', '1',
                    '-pix_fmt', '+yuv420p', '-f', 'rawvideo', '-')
    media.ensure(len(data) == count * SIZE, 'Unexpected CIF picture count or size')
    return [data[i:i + SIZE] for i in range(0, len(data), SIZE)]


def cases(root, cache, offline):
    for name in ['crew', 'akiyo']:
        row = bench.BY_ID[name]
        media.ensure(row['track'] == 'core' and row['split'] != 'reserve'
                     and row['bytes'] < 48_000_000
                     and row['url'] == f'https://media.xiph.org/video/derf/y4m/{name}_cif.y4m',
                     'Expected public non-reserve CIF source')
        media.room(root, FLOOR)
        src = media.source(row, cache, root, offline, FLOOR)
        a = root / f'{name}-a.mp4'
        # Override input rate before decode so no source pictures are dropped.
        media.ff('-r', '24', '-i', src, '-frames:v', '48', '-pix_fmt', 'yuv420p',
                 '-an', '-c:v', 'libx264', '-crf', '13', '-threads', '2', a)
        pictures = pixels(a, 48)
        ids = {picture: i for i, picture in enumerate(pictures)}
        media.ensure(len(ids) == 48, f'{name} needs distinct reference pictures')
        fps = ['-vf', 'fps=30']
        deliveries = pixels(a, 60, *fps)
        truth = [ids[p] for p in deliveries]
        media.ensure(truth == run.controls.CLEAN, 'Unexpected 24 to 30 repeat phase')
        for crf, gop in [(16, 250), (23, 12)]:
            label = f'{name}-crf{crf}'
            b = root / f'{label}.mp4'
            media.ff('-i', a, '-an', *fps, '-c:v', 'libx264', '-threads', '1',
                     '-crf', str(crf), '-g', str(gop), b)
            yield label, a, b, truth, {}
        if name != 'crew':
            continue
        # Replace both copies of every repeat with the same weak blend.
        # Reject unchanged rounded inputs and any accidental source collision.
        altered = truth.copy()
        changes = []
        for slot in range(1, 60, 5):
            i = truth[slot]
            mix = run.controls._mix(pictures[i], pictures[i + 1], 1)
            media.ensure(mix not in ids, 'Blend collapsed into a source picture')
            changes.append(sum(x != y for x, y in zip(mix, pictures[i])))
            deliveries[slot:slot + 2] = [mix, mix]
            altered[slot:slot + 2] = [None, None]
        b = root / 'crew-twins-blend-01.mp4'
        media.ff('-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '352x288',
                 '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264',
                 '-threads', '1', '-crf', '16', '-g', '250', b, data=b''.join(deliveries))
        yield b.stem, a, b, altered, {'changed_samples_per_twin': changes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('baseline', 'trial', 'out'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(dir=args.out.parent) as scratch:
        for name, a, b, truth, details in cases(Path(scratch), args.cache, not args.download):
            row = run.audit(name, a, b, truth, args.baseline.resolve(), args.trial.resolve(), 'file')
            row.update(details)
            results.append(row)
            print(json.dumps(row), flush=True)
            args.out.write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
