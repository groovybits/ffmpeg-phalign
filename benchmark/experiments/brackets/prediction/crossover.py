# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exchange only the decoded center, preserving the timestamps and every other sample."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import numpy as np

import media
from predict import cases, compare, ensure, fixture, room


def measure_raw(tmp, ref, reference, pixels, build, gold):
    with tempfile.TemporaryDirectory(dir=tmp) as job:
        root = Path(job)
        path = root/'samples.nut'
        data = pixels.tobytes()
        media.ff('-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s:v', '704x480',
                 '-framerate', '30000/1001', '-i', 'pipe:0', '-vf', 'setsar=10/11',
                 '-enc_time_base', '1:90000', '-c:v', 'rawvideo', '-threads', '1',
                 '-fps_mode', 'passthrough', '-f', 'nut', path, data=data)
        report = json.loads(compare._invoke([
            'ffprobe', '-v', 'error', '-show_entries',
            'stream=time_base,pix_fmt,sample_aspect_ratio,r_frame_rate:frame=pts',
            '-of', 'json', path]).stdout)
        ensure([f['pts'] for f in report['frames']] == [3003*i for i in range(43)],
               'Delivery PTS changed')
        stream = report['streams'][0]
        ensure((stream['time_base'], stream['pix_fmt'], stream['sample_aspect_ratio'],
                stream['r_frame_rate']) == ('1/90000', 'yuv420p', '10:11', '30000/1001'),
               'Delivery format changed')
        ensure(np.array_equal(fixture.decode(build[1], path, 43), pixels), 'Raw replay changed')
        meta = dict(stream, frames=43, first_pts=0, step=3003, width=704, height=480)
        pairs, added = fixture.measure(root, build, [ref, path], [reference, meta], gold)
        return dict(decoded=sha256(data).hexdigest(), pairs=sorted(pairs),
                    wrong=sorted(pairs-gold), ticker=sorted(added))


def crossover(tmp, srcs, group, build, floor):
    case = group[0]
    spec = geom, title, _, _ = case['name'].split('.')
    starts = fixture.test.FRESH if 'fresh' in case['file'] else fixture.test.STARTS
    paths, meta, gold, _ = fixture.test.assemble(tmp, srcs, spec, starts)
    ensure([m['sha256'] for m in meta] == case['streams'], 'Control encoder drift')
    clean = fixture.decode(build[1], paths[1], 43)
    holes = {tuple(h['pair']) for h in case['holes']}

    def run(c, pixels, truth, swap=None):
        room(tmp, floor)
        info = measure_raw(tmp, paths[0], meta[0], pixels, build, truth)
        return dict(name=case['name'], start=starts[title], dose=c['dose'],
                    swap=swap, streams=c['streams'], **info)

    yield run(case, clean, gold)
    for c in group[1:]:
        sub = tmp / str(c['dose'])
        sub.mkdir()
        path, info = fixture.changed(sub, srcs[title], starts[title], title, geom, holes, c['dose'])
        ensure([meta[0]['sha256'], info['sha256']] == c['streams'], 'Edit encoder drift')
        edited = fixture.decode(build[1], path, 43)
        yield run(c, edited, gold-holes)
        for i, j in c['targets']:
            for center in ('edited', 'clean'):
                if center == 'edited':
                    pixels, donor, truth = clean.copy(), edited, gold-{(i, j)}
                else:
                    pixels, donor, truth = edited.copy(), clean, (gold-holes) | {(i,j)}
                pixels[j] = donor[j]
                yield run(c, pixels, truth, [i, j, center])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('cache', 'build', 'out'):
        p.add_argument('--' + k, type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    build = [args.build.resolve()/k for k in ('framealign', 'ffmpeg')]
    with args.out.open('x') as out:
        for group in cases():
            with tempfile.TemporaryDirectory(dir=args.out.parent) as d:
                tmp = Path(d).resolve()
                room(tmp, floor)
                srcs = {k:media.source(fixture.test.bench.BY_ID[k], args.cache, tmp, True, floor)
                        .resolve() for k in ('crew', 'akiyo')}
                for row in crossover(tmp, srcs, group, build, floor):
                    print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
                    print(row['name'], row['start'], row['dose'], row['swap'],
                          len(row['pairs']), row['wrong'], flush=True)


if __name__ == '__main__':
    main()
