# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exercise Rust and FFmpeg on local, authored renditions of short raw excerpts.

No network inputs, quality scores or user metadata are needed. Temporary output is
local. Keep the cache and raw case-level reports private.
"""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import numpy as np


# label, delivery container, rate, intended GOP, transformation, encoder arguments
PROFILES = [
    ('avc_closed', 'mkv', '24', 48, 'linear',
     'libx264 -preset veryfast -crf 24 -bf 3 -sc_threshold 0'),
    ('avc_open', 'mp4', '24000/1001', 96, 'cut',
     'libx264 -preset fast -crf 32 -bf 4 -sc_threshold 0 -x264-params open-gop=1 '
     '-movflags +frag_keyframe+empty_moov+default_base_moof'),
    ('mpeg2_tff', 'ts', '30000/1001', 15, 'repeat',
     'mpeg2video -q:v 4 -bf 2 -flags +ilme+ildct -vf setfield=tff -field_order tt'),
    ('hevc_main10', 'mp4', '24', 120, 'linear',
     'libx265 -preset ultrafast -crf 30 -pix_fmt yuv420p10le -tag:v hvc1 '
     '-x265-params pools=none:frame-threads=1:wpp=0:log-level=error:scenecut=0'),
    ('vp9_half', 'webm', '12', 60, 'half',
     'libvpx-vp9 -deadline realtime -cpu-used 6 -b:v 0 -crf 37'),
    ('av1_web', 'webm', '24', 72, 'linear',
     'libsvtav1 -preset 12 -crf 38 -svtav1-params lp=1:pin=0'),
    ('prores_intra', 'mov', '25', 1, 'linear',
     'prores_ks -profile:v 1 -pix_fmt yuv422p10le'),
    ('avc_lowdelay', 'ts', '60000/1001', 60, 'double',
     'libx264 -preset ultrafast -tune zerolatency -bf 0 -crf 32 -sc_threshold 0'),
    ('avc_scene', 'mp4', '24', 120, 'linear',
     'libx264 -preset fast -crf 28 -bf 3 -sc_threshold 40'),
    ('avc_mixed', 'mkv', '24', 24, 'mixed',
     'libx264 -preset veryfast -crf 29 -bf 2 -sc_threshold 0'),
    ('avc_chroma', 'mkv', '24', 12, 'chroma',
     'libx264 -preset veryfast -crf 26 -bf 2 -sc_threshold 0'),
    ('mpeg2_bff', 'ts', '25', 12, 'linear',
     'mpeg2video -q:v 5 -bf 2 -flags +ilme+ildct -vf setfield=bff -field_order bb'),
    ('avc_faint', 'mp4', '24', 48, 'faint',
     'libx264 -preset fast -crf 30 -bf 3 -sc_threshold 0'),
]


VFR = [
    ('avc_vfr', 'mkv', '24', 36, 'vfr',
     'libx264 -preset veryfast -crf 29 -bf 3 -sc_threshold 0'),
    ('avc_vfr_chroma', 'mkv', '24', 36, 'vfr_chroma',
     'libx264 -preset veryfast -crf 29 -bf 3 -sc_threshold 0'),
]


def pts_expr(values, start=0):
    """Balanced lookup to avoid rounding sparse PTS onto a nominal rate."""
    if len(values) == 1:
        return str(values[0])
    n = len(values)//2
    return f'if(lt(N,{start+n}),{pts_expr(values[:n], start)},{pts_expr(values[n:], start+n)})'


def run(args, data=None, allowed=(0,), env=None):
    proc = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=120, env=env)
    if proc.returncode not in allowed:
        raise RuntimeError(Path(args[0]).name, proc.returncode, proc.stderr[-600:].decode(errors='replace'))
    return proc


def general(*args, data=None):
    return run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-n', '-filter_threads', '1',
                '-protocol_whitelist', 'file,pipe', '-threads', '1', *args], data=data).stdout


def encode(data, path, shape, rate, codec, gop, timestamps=None):
    w, h = shape
    options = []
    if timestamps is not None:
        graph = "settb=expr=1/1000,setpts='" + pts_expr(timestamps) + "'"
        options = ['-vf', graph, '-enc_time_base:v', '1:1000']
    general('-f', 'rawvideo', '-s', f'{w}x{h}', '-pix_fmt', 'yuv420p', '-r', rate,
            '-i', 'pipe:0', '-map', '0:v:0', '-fps_mode', 'passthrough', '-an', '-threads', '1',
            '-g', str(gop), '-c:v', *codec.split(), *options, path, data=data)


def chunks(data, size):
    assert data and len(data) % size == 0
    return [memoryview(data)[k:k+size] for k in range(0, len(data), size)]


def lineage(n, change):
    ids = list(range(n))
    if change == 'cut':
        ids = ids[:n//4] + ids[n//3:2*n//3] + ids[3*n//4:]
    elif change == 'half':
        ids = ids[::2]
    elif change == 'repeat':
        ids = [i*4//5 for i in range(n*5//4)]
    elif change == 'double':
        ids = [i*2//5 for i in range(n*5//2)]
    elif change == 'mixed':
        ids = [i for i in ids if i < n//3 or i >= 2*n//3 or i % 3 != 1]
    elif change.startswith('vfr'):
        ids = [i for i in ids if i < n//4 or i >= 3*n//4 or
               (i % 2 == 0 if i < n//2 else i % 3 != 1)]
        return ids, ({j for j, i in enumerate(ids) if n//4 <= i < 3*n//4 and j % 19}
                     if change == 'vfr_chroma' else set())
    altered = {j for j in range(n//4, 3*n//4) if j % 19 != 0} if change in ('chroma', 'faint') else set()
    return ids, altered


def author(source, ids, altered, change, shape):
    w, h = shape
    out = bytearray(b''.join(source[i] for i in ids))
    stride = w*h*3//2
    edits = set()
    for j in altered:
        i = ids[j]
        current = np.frombuffer(out, dtype='u1', count=stride, offset=j*stride)
        donor = np.frombuffer(source[i+1], dtype='u1')
        weight = 17 if change.endswith('chroma') else 5
        for k, (offset, scale) in enumerate(((0, 1), (w*h, 2), (w*h*5//4, 2))):
            if change.endswith('chroma') and k == 0:
                continue
            width, height = w//scale, h//scale
            def box(frame):
                plane = frame[offset:offset+width*height].reshape(height, width)
                return plane[height//5:4*height//5, width//6:5*width//6]
            region = box(current)
            region[:] = ((100-weight)*region.astype('u2') + weight*box(donor).astype('u2')+50)//100
        if current.tobytes() != source[i]:
            edits.add(j)
    return out, edits


def probe(path, rate, count, shape, timestamps=None):
    args = ['ffprobe', '-v', 'error', '-threads', '1', '-protocol_whitelist', 'file,pipe',
            '-select_streams', 'v:0', '-show_entries',
            'stream=width,height,time_base,pix_fmt:frame=best_effort_timestamp,key_frame,pict_type,interlaced_frame,top_field_first',
            '-of', 'json', path]
    doc = json.loads(run(args).stdout)
    stream, rows = doc['streams'][0], doc['frames']
    assert (stream['width'], stream['height']) == shape and len(rows) == count
    tb = Fraction(stream['time_base'])
    pts = [row['best_effort_timestamp'] for row in rows]
    assert all(a < b for a, b in zip(pts, pts[1:]))
    if timestamps is None:
        assert max(abs((t - pts[0])*tb - i/Fraction(rate)) for i, t in enumerate(pts)) <= max(tb, Fraction(1,1000))
    else:
        assert [t*tb*1000 for t in pts] == timestamps
    return dict(pixel_format=stream['pix_fmt'], frames=len(rows),
                keys=[j for j, r in enumerate(rows) if r['key_frame']],
                types=dict(Counter(r['pict_type'] for r in rows)),
                interlaced=sum(r.get('interlaced_frame', 0) for r in rows),
                top_first=sum(r.get('top_field_first', 0) for r in rows))


def score(src, out, ids, edited, pairs):
    src_hash, dst_hash = [[sha256(frame).digest() for frame in side] for side in (src, out)]
    src_count, dst_count, origins = map(Counter, (src_hash, dst_hash, ids))
    ambiguous = {j for j, i in enumerate(ids)
                 if origins[i] > 1 or src_count[src_hash[i]] > 1 or dst_count[dst_hash[j]] > 1}
    exact = {(i,j) for j,i in enumerate(ids) if j not in ambiguous | edited}
    hits = {(i,j) for i,j,_ in pairs}
    on_time = {(i,j) for i,j in hits if ids[j] == i}
    modified = sum(j in edited for i,j in on_time)
    return dict(eligible=len(exact), correct=len(hits & exact), accepted=len(hits),
                missed=len(exact - hits), modified=len(edited), ambiguous=len(ambiguous - edited),
                accepted_modified=modified, accepted_ambiguous=len(on_time - exact)-modified,
                off_time=len(hits - on_time), frames=len(ids))


def compare(tools, paths, raw, tmp):
    cli, ff = tools/'framealign', tools/'ffmpeg'
    result = json.loads(run([cli, '--regional-recovery', '--trace-gaps', *paths], allowed=(0, 2),
                            env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff))).stdout)
    pairs = result['pairs']
    assert [result['left_count'], result['right_count']] == list(map(len, raw))
    assert len(pairs) == len(result['matched_steps']) == result['matched_count']
    assert all(a[0] < b[0] and a[1] < b[1] for a, b in zip(pairs, pairs[1:]))
    cmd = [ff, '-nostdin', '-nostats', '-hide_banner', '-xerror', '-y', '-filter_complex_threads', '1']
    for path in paths:
        cmd.extend(['-protocol_whitelist', 'file,pipe', '-threads', '1', '-i', path])
    cmd.extend(['-filter_complex', '[0:v][1:v]framealign=regional_recovery=1:trace_gaps=1[a][b]'])
    for label in 'ab':
        cmd.extend(['-map', '['+label+']', '-fps_mode', 'passthrough', '-c:v', 'rawvideo',
                    '-pix_fmt', 'yuv420p', '-threads', '1', '-f', 'rawvideo', tmp/(label+'.raw')])
    log = run(cmd).stderr.decode()
    matches = re.findall(r'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                         r'reference_pts=(-?\d+) candidate_pts=(-?\d+) steps=(\d+),(\d+),(\d+)', log)
    assert len(matches) == len(pairs)
    pts = [result[key + '_timing']['pts_us'] for key in ('left', 'right')]
    for k, row in enumerate(matches):
        n, i, j, bits, t, u, *steps = map(int, row)
        assert n == k and [i,j,bits] == pairs[k] and steps == result['matched_steps'][k]
        assert [1000*t, 1000*u] == [pts[0][i], pts[1][j]]
    for side, label in enumerate('ab'):
        with (tmp/(label+'.raw')).open('rb') as stream:
            for row in pairs:
                expected = raw[side][row[side]]
                assert stream.read(len(expected)) == expected
            assert not stream.read(1)
    gaps = re.findall(r'gap_hint reference=(\d+) candidate=(\d+)', log)
    assert [list(map(int, row)) for row in gaps] == [r[:2] for r in result['gap_hints']['rows']]
    return pairs, result['regional']['initial_withheld']


def trial(source, ref, spec, shape, tmp, cache, tools):
    name, ext, rate, gop, change, codec = spec
    ids, altered = lineage(len(source), change)
    timestamps = [83 + round(1000*i/24) for i in ids] if change.startswith('vfr') else None
    path = cache/(name + '.' + ext)
    if altered or not path.exists():
        data, altered = author(source, ids, altered, change, shape)
    if not path.exists():
        staged = tmp/('delivery.'+ext)
        encode(data, staged, shape, rate, codec, gop, timestamps)
        staged.replace(path)
    info = probe(path, rate, len(ids), shape, timestamps)
    if name.startswith('mpeg2_'):
        assert info['interlaced'] == len(ids)
        assert info['top_first'] == (len(ids) if name == 'mpeg2_tff' else 0)
    if name == 'hevc_main10':
        assert info['pixel_format'] == 'yuv420p10le'
    if name == 'prores_intra':
        assert info['types'] == {'I':len(ids)}
    decoded = general('-i', path, '-map', '0:v:0', '-threads', '1', '-fps_mode', 'passthrough',
                      '-f', 'rawvideo', '-pix_fmt', 'yuv420p', 'pipe:1')
    other = chunks(decoded, len(source[0]))
    assert len(other) == len(ids)
    delivery = path
    if ext != 'mkv':
        delivery = tmp/'decoded.mkv'
        encode(decoded, delivery, shape, rate, 'ffv1', 1)
    pairs, withheld = compare(tools, [ref, delivery], [source, other], tmp)
    reverse, back = compare(tools, [delivery, ref], [other, source], tmp)
    assert pairs == [[j,i,d] for i,j,d in reverse], 'pair asymmetry'
    assert withheld == [[j,i] for i,j in back], 'withheld asymmetry'
    return dict(scores=score(source, other, ids, altered, pairs), delivered=info,
                decoded=sha256(decoded).hexdigest(), pairs=pairs, withheld=withheld)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('sources', 'tools', 'cache', 'result'):
        parser.add_argument(field, type=Path)
    parser.add_argument('--case', help='Only run this sNN source identifier')
    parser.add_argument('--profile', action='append', help='Only selected recipes for this case (repeatable)')
    parser.add_argument('--hd', action='store_true')
    parser.add_argument('--quick', action='store_true')
    parser.add_argument('--vfr', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    os.umask(0o077)
    version = {k:sha256((args.tools/k).read_bytes()).hexdigest() for k in ('framealign','ffmpeg')}
    if args.hd and args.vfr:
        parser.error('Use the 192-picture source set for rate-switching tests')
    profile_id = sha256(str(VFR if args.vfr else PROFILES).encode()).hexdigest()
    shape, count = ((1280,720),48) if args.hd else ((320,180),192)
    size = shape[0]*shape[1]*3//2
    files = sorted(args.sources.glob('s[0-9][0-9]/a.yuv'))
    if args.case:
        files = [path for path in files if path.parent.name == args.case]
    assert files
    args.result.mkdir(exist_ok=True, parents=True)
    args.cache.mkdir(exist_ok=True, parents=True)
    for path in files:
        ident = path.parent.name
        data = path.read_bytes()
        assert len(data) == size*count
        source = chunks(data, size)
        key = sha256(data).hexdigest()
        cache = args.cache/key/profile_id
        cache.mkdir(exist_ok=True, parents=True)
        result = args.result/(ident+'.json')
        if result.exists():
            report = json.loads(result.read_text())
            assert (report['tools'], report['source'], report['settings']) == (version, key, profile_id)
        else:
            report = dict(tools=version, source=key, settings=profile_id, trials={})
        if args.vfr:
            settings = VFR
        elif args.quick:
            settings = PROFILES
        elif args.hd:
            settings = [PROFILES[k] for k in (0,1,3,10)]
        else:
            settings = PROFILES if ident in ('s02','s04','s06','s09','s12') else PROFILES[:3]
        if args.profile:
            unavailable = set(args.profile) - {row[0] for row in settings}
            if unavailable:
                parser.error('Unavailable profile for this case: ' + ', '.join(sorted(unavailable)))
            settings = [row for row in settings if row[0] in args.profile]
        with TemporaryDirectory(dir=args.cache) as folder:
            ref = Path(folder)/'reference.mkv'
            encode(data, ref, shape, '24', 'ffv1', 1)
            for spec in settings:
                if spec[0] in report['trials']:
                    continue
                print(ident, spec[0], flush=True)
                with TemporaryDirectory(dir=folder) as d:
                    row = trial(source, ref, spec, shape, Path(d), cache, args.tools)
                    report['trials'][spec[0]] = row
                    stage = result.with_suffix('.tmp')
                    stage.write_text(json.dumps(report, sort_keys=True))
                    stage.replace(result)
        if args.quick:
            break


if __name__ == '__main__':
    main()
