# SPDX-License-Identifier: LGPL-2.1-or-later
"""Diagnostic only. The clean delivery and source template never enter the matcher."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'prediction'), str(HERE.parents[2])]
import numpy as np
from design import GOLD, CENTERS, plan, frozen
from predict import PROFILES, encode, probe, fixture, compare, ensure, room, sha, INPUT

# A and B have different tickers. Restrict all diagnostic scores to the top 360 lines.
def templates(root):
    raw = root/'stamped1.y4m'
    header, frames = fixture.test.pictures(raw)
    def cells(path):
        data = fixture.test.m.ff(*INPUT, path, '-vf', 'scale=720:480,format=yuv420p,crop=704:480:8:0:exact=1',
                                 *fixture.test.ts.RAW, '-')
        return fixture.cells(np.frombuffer(data, np.uint8).reshape(48, 720, 704))
    original = cells(raw)
    for sign in (-1, 1):
        # Simulate a separate one-percent edit at every eligible center before scaling.
        # The scaler is spatial, so this is equivalent to separate single-frame calls.
        path = root/f'template{sign}.y4m'
        with path.open('xb') as f:
            f.write(header)
            for i, frame in enumerate(frames):
                if i in CENTERS:
                    a, b = (np.frombuffer(frames[t], np.uint8).astype(np.int32) for t in (i, i+sign))
                    frame = ((99*a+b+50)//100).astype(np.uint8).tobytes()
                f.write(b'FRAME\n'+frame)
        yield cells(path) - original


def mpeg(path, raw):
    # Keep the H.264 test's resize, cut, raster and timestamps. Change delivery codec.
    vf = ("trim=end_frame=48,select='not(between(n,21,25))',scale=720:480,"
          "format=yuv420p,crop=704:480:8:0:exact=1,setdar=4/3:max=65535,settb=1/90000,setpts=N*3003")
    out = compare._invoke([
        'ffmpeg', '-nostdin', '-n', '-v', 'error', '-xerror', '-filter_threads', '1',
        '-progress', 'pipe:1', *INPUT, raw, '-map', '0:v:0', '-vf', vf,
        '-fps_mode', 'cfr', '-r', '30000/1001', '-frames:v', '43', '-threads', '1',
        '-c:v', 'mpeg2video', '-q:v', '4', '-sc_threshold', '1000000000', '-bf', '2', '-g', '15',
        '-output_ts_offset', '7', '-muxdelay', '0', '-f', 'mpegts', '-fs', str(8 << 20), path
    ]).stdout
    progress = dict(v.split(b'=', 1) for v in out.splitlines() if b'=' in v)
    ensure(progress[b'dup_frames'] == progress[b'drop_frames'] == b'0', 'CFR changed samples')
    doc = json.loads(compare._invoke([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'frame=pts,pict_type,key_frame:stream=width,height,time_base,codec_name,'
        'pix_fmt,display_aspect_ratio,r_frame_rate:format=format_name', '-of', 'json', *INPUT, path
    ]).stdout)
    meta = dict(width=704, height=480, time_base='1/90000', codec_name='mpeg2video',
                pix_fmt='yuv420p', display_aspect_ratio='4:3', r_frame_rate='30000/1001')
    ensure(doc['format']['format_name'] == 'mpegts' and meta.items() <= doc['streams'][0].items(),
           'Changed MPEG-2 format')
    frames = doc['frames']
    ensure([f['pts'] for f in frames] == [630000 + n*3003 for n in range(43)], 'Changed PTS')
    return (dict(meta, frames=43, first_pts=630000, step=3003, sha256=sha(path)),
            [n for n, f in enumerate(frames) if f['key_frame']], ''.join(f['pict_type'] for f in frames))


def corr(x, y):
    # Signed cosine similarity, in millionths. A zero vector supplies no evidence.
    norm = float(np.linalg.norm(x) * np.linalg.norm(y))
    return int(round(1e6 * float(np.sum(x*y)) / norm)) if norm else 0


def scores(ref, clean, actual, ideal):
    for i, j in GOLD:
        if i not in CENTERS:
            continue
        residual = actual[j] - clean[j]
        # Matched clean encode with ideal templates, then with decoded templates,
        # then real A/B with the same decoded templates. Never choose a known direction.
        proxy = [np.floor((ref[i+d] - ref[i] + 50) / 100) for d in (-1, 1)]
        yield [int(np.count_nonzero(residual)),
               *[corr(residual, donor[i]) for donor in ideal],
               *[corr(residual, donor) for donor in proxy],
               *[corr(actual[j] - ref[i], donor) for donor in proxy]]


def group(root, cache, build, floor, spec, old):
    (title, start), codec, length, cases = spec
    test = fixture.test
    src = test.m.source(test.bench.BY_ID[title], cache, root, True, floor).resolve()
    paths, meta, gold, _ = test.assemble(root, {title:src}, ('crop',title,title,'different'), {title:start})
    ensure(gold == set(GOLD), 'Unexpected cut')
    ref = fixture.cells(fixture.decode(build[1], paths[0], 48), crop=True)
    ideal = list(templates(root))
    profile = f'g{length}'
    PROFILES[profile] = length, 2
    for sign, positions in cases:
        room(root, floor)
        holes = {p for p in gold if p[0] in positions}
        with TemporaryDirectory(dir=root) as folder:
            tmp = Path(folder)
            raw = root/'stamped1.y4m'
            if sign:
                fixture.changed(tmp, src, start, title, 'crop', holes, sign)
                raw = tmp/'variant.y4m'
            b = tmp/'delivery.ts'
            if codec == 'h264':
                encode(b, raw, profile, [])
                info, keys, types = probe(b, profile, [])
            else:
                info, keys, types = mpeg(b, raw)
            # Measure both real front ends in both orders before consulting the clean decode.
            pairs, _ = fixture.measure(tmp, build, [paths[0], b], [meta[0], info], gold-holes)
            streams = [meta[0]['sha256'], info['sha256']]
            key = title, start, length, sign
            if codec == 'h264' and len(positions) != 1 and key in old:
                ensure((streams, sorted(map(list, pairs))) == old.pop(key), 'v41 replay changed')
            actual = fixture.cells(fixture.decode(build[1], b, 43))
            if not sign:
                clean = actual
            yield dict(title=title, start=start, codec=codec, gop=length, sign=sign, edits=positions,
                       streams=streams, raw=sha(raw), keys=keys, types=types, pairs=sorted(pairs),
                       scores=list(scores(ref, clean, actual, ideal)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('build','cache','out'):
        p.add_argument('--'+arg, type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    ensure(args.floor_gib >= 0, 'Negative reserve')
    floor = args.floor_gib * 2**30
    build = [(args.build/k).resolve(strict=True) for k in ('framealign','ffmpeg')]
    old = frozen()
    with args.out.open('x') as out:
        for spec in plan():
            room(args.out.parent, floor)
            with TemporaryDirectory(dir=args.out.parent) as folder:
                for row in group(Path(folder).resolve(), args.cache, build, floor, spec, old):
                    print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
                    print(row['title'], row['start'], row['codec'], row['gop'], row['sign'],
                          len(row['edits']), len(row['pairs']), row['keys'], flush=True)
    ensure(not old, 'Incomplete v41 replay')


if __name__ == '__main__':
    main()
