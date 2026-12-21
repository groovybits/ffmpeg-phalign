"""Compare elementary streams, timestamps and decoded pictures against clean encodes."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from test_cut_boundary import encode
from test_gap_orders import new_cases
from test_replays import decode, run
from test_tail_visibility import differences


def capture(ff, frames, q):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'clip.mkv'
        thumbs, pts = encode(path, frames, q, Fraction(30000, 1001))
        raw = decode(path)
        other = run([ff, '-v', 'error', '-nostdin', '-threads', '1', '-i', path,
                     '-pix_fmt', 'yuv420p', '-threads', '1', '-fps_mode', 'passthrough',
                     '-f', 'rawvideo', '-']).stdout
        assert other == b''.join(raw)
        if q == 0:
            assert other == frames.tobytes()
        stream = run(['ffmpeg', '-v', 'error', '-nostdin', '-i', path, '-map', '0:v:0',
                      '-c:v', 'copy', '-bsf:v', 'h264_mp4toannexb', '-f', 'h264', '-']).stdout
        assert stream and len(pts) == len(thumbs) == len(raw) == 64
        packets = run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_packets',
                       '-show_entries', 'packet=pts,dts,duration,flags,size,data_hash',
                       '-show_data_hash', 'sha256', '-of', 'json', path])
        records = json.loads(packets.stdout)['packets']
        assert len(records) == len(raw) and all('data_hash' in r for r in records)
        return stream, raw, thumbs, pts, records


def compare(ff):
    cache = {}
    for name, case, q, src, target, _, ids in new_cases():
        if case not in ('pulse5', 'blend5'):
            continue
        for level in ([0, q] if q == 28 else [q]):
            if (name, level) not in cache:
                cache[name, level] = capture(ff, src, level)
            a, x, u, times, packets_a = cache[name, level]
            b, y, v, pts, packets_b = capture(ff, target, level)
            assert times == pts
            before = differences(list(map(bytes, src)), list(map(bytes, target)))
            assert set(before) == {i for i, label in enumerate(ids) if label is None}
            if level == 0:
                assert differences(x, y) == before and a != b
            if a == b:
                assert x == y and u == v
            yield dict(scene=name, case=case, crf=level, input=before,
                       decoded=differences(x, y), thumbnail=differences(u, v),
                       identical_packets=sum(i == j for i, j in zip(packets_a, packets_b)),
                       same_stream=a == b, stream_sizes=[len(a), len(b)],
                       annex_b_sha256=[sha256(z).hexdigest() for z in (a, b)],
                       yuv_sha256=[sha256(b''.join(z)).hexdigest() for z in (x, y)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ff', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output file')
    rows = list(compare(args.ff.resolve(strict=True)))
    assert len(rows) == 12
    for r in rows:
        print(r['scene'], r['case'], r['crf'], 'identical H.264', r['same_stream'],
              'changed frames', len(r['decoded']), 'changed thumbnails', len(r['thumbnail']))
    with args.output.open('x') as f:
        json.dump(rows, f, indent=2)
        f.write('\n')


if __name__ == '__main__':
    main()
