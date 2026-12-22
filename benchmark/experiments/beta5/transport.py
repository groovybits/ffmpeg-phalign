# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check actual HLS segment losses and MPEG-TS clock steps on both native paths."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

SIZE = 352 * 192 * 3 // 2
FPS = 30
STEP = 90000 // FPS


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def ff(*args, data=None):
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-filter_threads', '1', '-n', *args]
    return subprocess.run(cmd, input=data, stdout=subprocess.PIPE, timeout=30, check=True).stdout


def capture(src, dst):
    # The HLS demuxer can mark the boundary packet corrupt after a segment
    # loss. Verify every decoded frame and PTS in the capture independently.
    cmd = ['ffmpeg', '-nostdin', '-loglevel', 'warning', '-protocol_whitelist', 'file,pipe',
           '-copyts', '-i', src, '-map', '0:v:0', '-c:v', 'copy', '-mpegts_copyts', '1',
           '-f', 'mpegts', '-n', dst]
    return subprocess.run(cmd, capture_output=True, check=True, timeout=30).stderr.decode()


def read_ts(path):
    data = ff('-protocol_whitelist', 'file,pipe', '-i', path, '-an', '-threads', '1',
              '-fps_mode', 'passthrough', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', 'pipe:1')
    pixels = [hashlib.sha256(data[i:i + SIZE]).digest() for i in range(0, len(data), SIZE)]
    cmd = ['ffprobe', '-v', 'error', '-protocol_whitelist', 'file,pipe', '-select_streams', 'v:0',
           '-show_frames', '-show_entries', 'frame=pts', '-of', 'json', path]
    pts = [int(f['pts']) for f in json.loads(subprocess.check_output(cmd, timeout=30))['frames']]
    require(len(data) == SIZE * len(pts), 'Partial frame or missing PTS')
    return pixels, pts


def fixtures(folder):
    data = ff('-f', 'lavfi', '-i', 'testsrc2=s=352x192:r=60:d=2', '-pix_fmt', 'yuv420p',
              '-threads', '1', '-f', 'rawvideo', 'pipe:1')
    require(len(data) == 120 * SIZE, 'Unexpected source length')
    frames = [data[i:i + SIZE] for i in range(0, len(data), SIZE)]
    require(len(set(frames)) == 120, 'Source must have unique pictures')
    a = folder / 'source.mp4'
    index = folder / 'stream.m3u8'
    source = ['-f', 'rawvideo', '-s', '352x192', '-pix_fmt', 'yuv420p', '-r']
    encode = ['-i', 'pipe:0', '-fps_mode', 'passthrough', '-an', '-c:v', 'libx264',
              '-threads', '1', '-g', '15', '-bf', '2']
    ff(*source, '60', *encode, '-crf', '13', a, data=data)
    ff(*source, '30', *encode, '-sc_threshold', '0', '-flags', '+cgop', '-crf', '23',
       '-f', 'hls', '-hls_time', '0.5', '-hls_playlist_type', 'vod',
       '-hls_flags', 'independent_segments', '-hls_segment_filename', folder / 'chunk%d.ts',
       index, data=b''.join(frames[::2]))
    chunks = [folder / f'chunk{i}.ts' for i in range(4)]
    links = [k for k in index.read_text().splitlines() if k.endswith('.ts')]
    require(links == [k.name for k in chunks], 'Expected four independent HLS segments')
    complete = folder / 'complete.ts'
    capture(index, complete)
    pixels, pts = read_ts(complete)
    require(len(pixels) == len(set(pixels)) == 60, 'Expected 60 unique compressed pictures')
    require(pts == [pts[0] + j * STEP for j in range(60)], 'Invalid source clock')
    for number in (1, 2):
        # Leave the URI in the playlist and physically remove the file.
        dst = folder / f'lost{number}.ts'
        missing = chunks[number]
        backup = missing.rename(folder / 'offline.ts')
        try:
            warning = capture(index, dst)
            require(f'Failed to open segment {number} ' in warning, 'Missing segment went unnoticed')
        finally:
            backup.rename(missing)
        slots = [j for j in range(60) if j // 15 != number]
        require(read_ts(dst) == ([pixels[j] for j in slots], [pts[j] for j in slots]),
                'Unexpected surviving pictures or lost timestamp gap')
        yield f'lost_segment_{number}', a, dst, slots, 15 * number
    for name, offset in [('jump', 36000), ('reset', -90000)]:
        dst = folder / f'{name}.ts'
        with dst.open('xb') as output:
            for k, chunk in enumerate(chunks):
                output.write(ff('-copyts', '-i', chunk, '-c', 'copy', '-mpegts_copyts', '1',
                                '-output_ts_offset', str(offset / 90000 if k >= 2 else 0),
                                '-mpegts_flags', '+initial_discontinuity', '-f', 'mpegts', 'pipe:1'))
        expected = pts[:30] + [t + offset for t in pts[30:]]
        require(read_ts(dst) == (pixels, expected), 'Unexpected TS pictures or clock step')
        yield name, a, dst, list(range(60)), 30


def measure(run, builds, name, a, b, slots, split):
    # 30 fps delivery slot j contains exactly source picture 2 * slots[j].
    expected = {(2 * i, j) for j, i in enumerate(slots)}
    maps = []
    for build in builds:
        both = []
        for reverse in (False, True):
            left, right = (b, a) if reverse else (a, b)
            result = run(build, left, right, False, 'regional')
            both.append([(j, i) if reverse else (i, j) for i, j, _ in result['pairs']])
        require(both[0] == both[1], name + ' differs under input reversal')
        maps.append(set(both[0]))
    old, new = maps
    require(old <= new <= expected, f'{name} lost {sorted(old-new)}, wrong {sorted(new-expected)}')
    row = dict(name=name, eligible=len(expected), prior=len(old), current=len(new),
               gained=sorted(new - old), lost=sorted(old - new), wrong=sorted(new - expected))
    for label, side in [('before', {(i, j) for i, j in expected if j < split}),
                        ('after', {(i, j) for i, j in expected if j >= split})]:
        require(bool(side & old), name + ' lacks prior matches ' + label)
        row[label] = dict(eligible=len(side), prior=len(side & old), current=len(side & new))
    print(name, len(old), 'to', len(new), 'of', len(expected), row['before'], row['after'], flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('baseline', 'trial', 'out'):
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--checker', type=Path, default=Path(__file__).resolve().parents[1] / 'cadence-repeat')
    args = parser.parse_args()
    require((args.checker / 'run.py').is_file(), 'Expected cadence-repeat checker')
    sys.path.insert(0, str(args.checker.resolve()))
    from run import run
    builds = [args.baseline.resolve(), args.trial.resolve()]
    with TemporaryDirectory() as work:
        results = [measure(run, builds, *case) for case in fixtures(Path(work))]
    args.out.write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
