# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify one progressive comparison at a time, with no media files on disk."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import argparse
import json
import os
import runpy
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
budget = runpy.run_path(str(HERE/'hole-budget.py'))
from replay import bench, m, ensure  # noqa: E402

FLOOR = 16 * 2**30
W, H = 256, 144


def encode(raw, rate, case):
    # Reuse the benchmark encoder options exactly. Redirect only the Matroska
    # output and metadata probe. Reject any difference in PTS or decoded YUV.
    ff = m.ff
    probe = subprocess.check_output
    stream = None

    def pack(*args, data=None):
        nonlocal stream
        ensure(args[-1] == 'memory.mkv' and stream is None, 'Unexpected encoder call')
        stream = ff(*args[:-1], '-f', 'matroska', 'pipe:1', data=data)

    def inspect(cmd, **kwargs):
        ensure(cmd[0] == 'ffprobe' and cmd[-1] == 'memory.mkv', 'Unexpected probe')
        return probe(cmd[:-1]+['pipe:0'], input=stream, **kwargs)

    with patch.object(m, 'ff', pack), patch.object(subprocess, 'check_output', inspect):
        stamps = m.encode(raw, rate, 'memory.mkv', case)
    data = ff('-i', 'pipe:0', '-map', '0:v:0', '-an', '-vf', 'format=yuv420p',
              '-frames:v', str(len(raw)), '-fps_mode', 'passthrough', '-threads', '1',
              '-f', 'rawvideo', '-', data=stream)
    return data, stamps


def delivered(ref, other, row):
    case = row['case']
    raw, lineage, ar, br, pts, boundary = m.progressive(ref, case, other)
    ensure(pts is None and [ar, br] == row['rate'] and lineage == row['lineage']
           and boundary == row['boundary'], 'Changed recipe')
    data, stamps = encode(raw, br, case)
    ensure(stamps == row['pts_ms'][1], 'Changed encoded clock')
    pair = [b''.join(ref), data]
    ensure([sha256(v).hexdigest() for v in pair] == row['decoded_sha256'], 'Changed decoded pixels')
    return pair


def explain(images, pts, anchors, phase):
    meta = json.dumps(dict(w=W, h=H, anchors=anchors, phase=phase, pts=pts)).encode()
    payload = bytearray(struct.pack('<I', len(meta)) + meta)
    for ts, frames in zip(pts, images, strict=True):
        ensure(1 <= len(ts) <= 300 and len(frames)==m.SIZE*len(ts), 'Invalid input')
        payload.extend(m.ff(*m.raw_input(m.CLOCK), '-an', '-threads', '1', '-pix_fmt', 'rgba',
                            '-f', 'rawvideo', '-', data=frames))
    return json.loads(subprocess.check_output(['node', HERE/'votes.cjs'], input=payload, timeout=90))


def checksum(v):
    return sha256(json.dumps(v, separators=(',', ':'), sort_keys=True).encode()).hexdigest()


def checkpoint(path, signature, calculate):
    if path.exists():
        cached = json.loads(path.read_bytes())
        ensure(cached['signature'] == signature, 'Changed input. Use a separate checkpoint folder.')
        ensure(cached['digest'] == checksum(cached['rows']), 'Damaged checkpoint')
        return cached['rows']
    result = calculate()
    data = dict(rows=result, digest=checksum(result), signature=signature)
    temporary = path.with_suffix('.partial')
    temporary.write_text(json.dumps(data, sort_keys=True))
    os.replace(temporary, path)
    # A fresh sorted set of coordinate tuples must compare like the same
    # data loaded from JSON on resume and in --verify mode.
    return json.loads(path.read_bytes())['rows']


def summary(records, split):
    totals = defaultdict(Counter)
    for name, case in records.items():
        for tag in ('all', case['group'], 'source/'+name.split('.')[0]):
            tally = totals[tag]
            tally['cases'] += 1
            for row in case['rows']:
                names = ['weak', 'contrary', 'peak', 'repeat', 'change']
                flags = [row['wins'] < 2, row['losses'] > 0, row['peak'] > 16, row['repeat'], row['change']]
                first = flags.index(True) if any(flags) else -1
                ensure(first == row['first'], 'Reasons disagree')
                tally['n'] += 1
                tally[names[first]+'_first' if first>=0 else 'passed'] += 1
                for key, on in zip(names, flags, strict=True):
                    tally[key] += int(on)
    return dict(split=split, cases=records, counts=dict(totals))


def probe(exe, images, pts, anchors, phase):
    values = [W, H, len(pts[0]), len(pts[1]), len(anchors), len(phase)]
    for x, y in [*anchors, *phase]:
        values.extend((x, y))
    header = struct.pack('<'+'I'*len(values), *values)
    raw = subprocess.check_output([exe], input=header + b''.join(images), timeout=60)
    return json.loads(raw)


def rivals(records, split):
    totals = defaultdict(Counter)
    for name, case in records.items():
        for tag in ('all', case['group'], 'source/'+name.split('.')[0]):
            tally = totals[tag]
            tally['cases'] += 1
            for n, ratio, nearest, robust, margin, patch, ridge in case['rows']:
                ensure(n <= 8 and margin <= robust <= nearest and ratio <= nearest, 'Bad rank')
                tally.update(n=1, anchors=int(n>=4), ratio=ratio, nearest=nearest, robust=robust,
                             margin=margin, screened=int(robust and not patch),
                             strict=int(margin and not patch), filtered=int(robust and not patch and not ridge),
                             conservative=int(margin and not patch and not ridge))
    return dict(split=split, cases=records, counts=dict(totals))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('clock', type=Path)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--checkpoints', type=Path, required=True)
    p.add_argument('--split', choices=('development', 'evaluation'), default='development')
    p.add_argument('--verify', type=Path)
    p.add_argument('--stop-file', type=Path)
    p.add_argument('--rival', type=Path, help='use the Rust comparison in place of vote counts')
    args = p.parse_args()
    args.checkpoints.mkdir(parents=True, exist_ok=True)
    prior = json.loads((HERE/'hole-counts.json').read_bytes())
    groups = defaultdict(list)
    for name, row, trace, accepted, offers in budget['inventory'](args.clock):
        kind = budget['fc'].category(row['case'])
        if row['split'] != args.split or kind not in ('edits', 'compression') or not offers['phase']:
            continue
        phase = sorted(offers['phase'])
        ensure(offers['phase'] <= budget['fc'].validate_truth(row)-accepted, 'Timing mismatch')
        groups[row['source']].append((name, row, trace['pairs'], phase, kind))
    files = [Path(__file__), HERE/'votes.cjs', HERE/'short-gap.cjs', HERE/'short-guard.cjs',
             HERE/'hole-budget.py', args.clock, Path(m.__file__)]
    version = checksum([m.sha(f) for f in files] + [m.sha(Path(shutil.which(x))) for x in ('ffmpeg', 'ffprobe', 'node')])
    if args.rival:
        version = checksum([version, m.sha(args.rival)])
    result = {}
    for source, group in groups.items():
        loaded = {}
        def get(ident):
            if ident not in loaded:
                entry = bench.BY_ID[ident]
                ensure(entry['split'] == args.split and entry['kind']=='progressive', 'Invalid source')
                f = m.source(entry, args.cache, args.checkpoints, True, FLOOR)
                loaded[ident] = m.decode(f, m.N, True)
            return loaded[ident]
        for name, row, anchors, phase, kind in group:
            if args.stop_file and args.stop_file.exists():
                raise RuntimeError('Foreground work started')
            def calculate():
                # No on-disk video. Only a small JSON record is checkpointed.
                ensure(shutil.disk_usage(args.checkpoints).free >= FLOOR+2**20, 'Respect free-space floor')
                ref = get(source)
                other = get(bench.BY_ID[source]['other']) if row['case']=='ad_insert' else None
                pair = delivered(ref, other, row)
                pts = [[1000*t for t in ts] for ts in row['pts_ms']]
                if args.rival:
                    return probe(args.rival, pair, pts, anchors, phase)
                return explain(pair, pts, anchors, phase)
            signature = checksum([version, name, anchors, phase, row['decoded_sha256'], row['pts_ms']])
            rows = checkpoint(args.checkpoints/(name+'.json'), signature, calculate)
            ensure(len(rows) == len(phase), 'Phase size changed')
            if not args.rival:
                ensure(sum(v['first'] < 0 for v in rows)==prior[name], 'Baseline changed')
            result[name] = dict(group=kind, rows=rows)
            print(name, len(rows), file=sys.stderr, flush=True)
    report = (rivals if args.rival else summary)(result, args.split)
    n = report['counts']['all']['n']
    ensure((len(result), n) == ((21,128) if args.split=='development' else (30,297)), 'Scope changed')
    if args.verify:
        ensure(report == json.loads(args.verify.read_bytes()), 'Different results')
        print('Verified', len(result), 'cases and', n, 'proposals')
    else:
        print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
