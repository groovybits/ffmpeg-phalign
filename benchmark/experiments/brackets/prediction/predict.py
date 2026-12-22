# SPDX-License-Identifier: LGPL-2.1-or-later
"""Vary only the H.264 delivery prediction settings on the v39 ticker errors."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import tempfile

import numpy as np

import compare
from experiments.brackets import run as fixture
from media import ensure, room, sha
from transport import INPUT

BASE = Path(fixture.__file__).parent
PROFILES = {'g15': (15, 2), 'ip': (15, 0), 'intra': (1, 0),
            'g8': (8, 2), 'g60': (60, 2), 'forced': (60, 2)}

# Offsets refer to the location of the IDR relative to the target, in display order.
IDR = {'prior': -1, 'forced': 0, 'next': 1}


def cases():
    def read(name):
        return json.loads((BASE / name).read_text())['cases']
    prior = {tuple(c['streams']): c['wrong'] for c in read('prior.json')}
    groups, controls = defaultdict(list), {}
    for c in read('guard/brackets.json'):
        label = c['file'], c['name']
        if not c['dose']:
            controls[label] = c
            continue
        c['targets'] = [v for v in c['wrong'] if v not in prior[tuple(c['streams'])]]
        if c['targets']:
            groups[label].append(c)
    ensure(len(groups) == 4 and sum(len(c['targets']) for g in groups.values() for c in g) == 8,
           'Changed test selection')
    for label, edits in groups.items():
        yield [controls[label], *edits]


def encode(path, raw, profile, targets):
    gop, bf = (1, 0) if profile == 'qp' else PROFILES[profile]
    force = []
    if profile in IDR:
        force = ['-forced-idr', '1', '-force_key_frames',
                 'expr:' + '+'.join(f'eq(n,{q})' for q in targets)]
    vf = ("trim=end_frame=48,select='not(between(n,21,25))',scale=720:480,"
          "format=yuv420p,crop=704:480:8:0:exact=1,setdar=4/3:max=65535,settb=1/90000,setpts=N*3003")
    report = compare._invoke([
        'ffmpeg', '-nostdin', '-n', '-v', 'error', '-xerror', '-filter_threads', '1',
        '-progress', 'pipe:1', *INPUT, raw, '-map', '0:v:0', '-vf', vf,
        '-fps_mode', 'cfr', '-r', '30000/1001', '-frames:v', '43', '-threads', '1',
        '-c:v', 'libx264', '-preset', 'veryfast', ('-qp' if profile == 'qp' else '-crf'), '23', '-sc_threshold', '0',
        '-bf', str(bf), '-g', str(gop), *force, '-output_ts_offset', '7',
        '-muxdelay', '0', '-f', 'mpegts', '-fs', str(8 << 20), path,
    ]).stdout
    stats = dict(line.split(b'=', 1) for line in report.splitlines() if b'=' in line)
    ensure(stats[b'dup_frames'] == stats[b'drop_frames'] == b'0', 'Changed frame count')


def probe(path, profile, targets):
    doc = json.loads(compare._invoke([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'frame=pts,pict_type,key_frame:stream=width,height,time_base,codec_name,'
        'pix_fmt,display_aspect_ratio,r_frame_rate:format=format_name', '-of', 'json', *INPUT, path
    ]).stdout)
    stream, frames = doc['streams'][0], doc['frames']
    expected = dict(width=704, height=480, time_base='1/90000', codec_name='h264',
                    pix_fmt='yuv420p', display_aspect_ratio='4:3', r_frame_rate='30000/1001')
    ensure(doc['format']['format_name'] == 'mpegts' and expected.items() <= stream.items(),
           'Changed video format')
    ensure([f['pts'] for f in frames] == [630000 + n*3003 for n in range(43)], 'Changed PTS')
    types = ''.join(f['pict_type'] for f in frames)
    keys = [n for n, f in enumerate(frames) if f['key_frame']]
    gop, bf = (1, 0) if profile == 'qp' else PROFILES[profile]
    want = [0, *targets] if profile in IDR else list(range(0, 43, gop))
    ensure(keys == want and all(types[n] == 'I' for n in keys), 'Unexpected key positions')
    ensure(set(types) <= set('IBP') and (bf or 'B' not in types), 'Unexpected types')
    return dict(stream, frames=43, first_pts=630000, step=3003, sha256=sha(path)), keys, types


def compare_group(tmp, srcs, group, build, floor, profiles):
    control = group[0]
    spec = geom, title, _, _ = control['name'].split('.')
    starts = fixture.test.FRESH if 'fresh' in control['file'] else fixture.test.STARTS
    paths, meta, gold, _ = fixture.test.assemble(tmp, srcs, spec, starts)
    ensure([m['sha256'] for m in meta] == control['streams'], 'Control digest mismatch')
    target_positions = sorted({j for c in group[1:] for i, j in c['targets']})
    holes = {tuple(h['pair']) for h in control['holes']}
    sources = [(paths[1], tmp/'stamped1.y4m')]
    for c in group[1:]:
        sub = tmp / str(c['dose'])
        sub.mkdir()
        b, info = fixture.changed(sub, srcs[title], starts[title], title, geom, holes, c['dose'])
        ensure([meta[0]['sha256'], info['sha256']] == c['streams'], 'Edit digest mismatch')
        sources.append((b, sub/'variant.y4m'))
    for profile in profiles:
        key_targets = [j + IDR.get(profile, 0) for j in target_positions]
        for (base, raw), c in zip(sources, group, strict=True):
            room(tmp, floor)
            with tempfile.TemporaryDirectory(dir=tmp) as d:
                dest = Path(d)
                if profile == 'g15':
                    b = base
                else:
                    b = dest/'delivery.ts'
                    encode(b, raw, profile, key_targets)
                info, keys, types = probe(b, profile, key_targets)
                pixels = fixture.decode(build[1], b, 43)
                if not c['dose']:
                    clean = pixels
                diff = np.count_nonzero(pixels != clean, axis=(1, 2)).tolist()
                truth = gold - holes if c['dose'] else gold
                pairs, added = fixture.measure(dest, build, [paths[0], b], [meta[0], info], truth)
                yield dict(profile=profile, name=c['name'], start=starts[title], dose=c['dose'],
                           targets=c.get('targets', []), edits=sorted(holes) if c['dose'] else [],
                           raw=sha(raw), streams=[meta[0]['sha256'], info['sha256']],
                           keys=keys, types=types, changed_samples=diff, pairs=sorted(pairs),
                           wrong=sorted(pairs-truth), ticker=sorted(added))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('cache', 'build', 'out'):
        p.add_argument('--' + k, type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--adjacent', action='store_true', help='Force IDRs one frame before or after each target')
    group.add_argument('--fixed-qp', action='store_true', help='Run only the all-intra QP 23 controls')
    args = p.parse_args()
    profiles = ['qp'] if args.fixed_qp else PROFILES
    if args.adjacent:
        profiles = ['prior', 'next']
        PROFILES.update({k: (60, 2) for k in profiles})
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib * 2**30
    build = [args.build.resolve()/k for k in ('framealign', 'ffmpeg')]
    with args.out.open('x') as out:
        for group in cases():
            with tempfile.TemporaryDirectory(dir=args.out.parent) as d:
                tmp = Path(d).resolve()
                room(tmp, floor)
                srcs = {k:fixture.test.m.source(fixture.test.bench.BY_ID[k], args.cache, tmp,
                                              True, floor).resolve() for k in ('crew', 'akiyo')}
                for r in compare_group(tmp, srcs, group, build, floor, profiles):
                    print(json.dumps(r, separators=(',', ':')), file=out, flush=True)
                    print(r['name'], r['start'], r['profile'], r['dose'], len(r['pairs']),
                          r['wrong'], r['keys'], flush=True)


if __name__ == '__main__':
    main()
