"""Generate two out-of-sync streams and test in-graph VMAF against a known edit."""
# Copyright (c) 2026 Christi Kennedy, Ensomnia Labs
# SPDX-License-Identifier: LGPL-2.1-or-later
import argparse
import csv
import json
import math
from pathlib import Path
import re
import shutil
import statistics
import subprocess

RATE, COUNT = 24, 144
ORDER = [None] * 4 + list(range(40)) + list(range(48, 104)) + [None] * 4 + list(range(104, COUNT))
TRUTH = [(i, j) for j, i in enumerate(ORDER) if i is not None]
INPUTS = ('reference.mkv', 'delivery.mkv')
FILTERS = {
    'phalign': 'phalign=window=32:sadd=1',
    'framealign': ('framealign=relock=1:texture=1:blend_guard=1:context=1:'
                   'guard_replays=1:guard_chroma=1'),
}
FLAGS = ('--phash mean64 --temporal --sadd --check-mixes --recover-overlays '
         '--relock --texture --blend-guard --context --guard-replays --guard-chroma').split()
PAIR = re.compile(r'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                  r'reference_pts=(-?\d+) candidate_pts=(-?\d+)')
KEEP_REF = "not(between(n,40,47))"
KEEP_OUT = "gte(n,4)*not(between(n,100,103))"


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def exe(name):
    path = shutil.which(name)
    check(path, f'Executable missing: {name}')
    return str(Path(path).resolve())


def run(folder, *args, data=None):
    result = subprocess.run(args, cwd=folder, input=data, capture_output=True, timeout=120)
    if result.returncode:
        raise SystemExit(result.stderr.decode(errors='replace')[-1800:])
    return result


def generate(folder):
    # Flip the test pattern at reference picture 72 to create a hard cut.
    base = ['ffmpeg', '-nostdin', '-v', 'error', '-n']
    src = 'testsrc2=size=640x360:rate=24:duration=6'
    pixels = run(folder, *base, '-f', 'lavfi', '-i', src, '-vf', "hflip=enable='gte(t,3)'",
                 '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-').stdout
    black = bytes([16]) * (640 * 360) + bytes([128]) * (640 * 180)
    size = len(black)
    check(len(pixels) == size * COUNT, 'Unexpected source length')
    delivery = b''.join(black if i is None else pixels[i*size:(i+1)*size] for i in ORDER)
    raw = ['-f', 'rawvideo', '-s', '640x360', '-pix_fmt', 'yuv420p', '-r', str(RATE), '-i', '-']
    run(folder, *base, *raw, '-c:v', 'ffv1', INPUTS[0], data=pixels)
    run(folder, *base, *raw, '-c:v', 'libx264', '-crf', '24', '-threads', '2',
        INPUTS[1], data=delivery)
    # Use the original stream clocks when checking pairs, not reindexed filter PTS.
    clocks = []
    for name in INPUTS:
        meta = json.loads(run(folder, 'ffprobe', '-v', 'error', '-select_streams', 'v:0',
                              '-show_entries', 'stream=time_base:frame=pts', '-of', 'json', name).stdout)
        check(meta['streams'][0]['time_base'] == '1/1000', 'Unexpected input time base')
        clocks.append([row['pts'] for row in meta['frames']])
        check(clocks[-1] == [(i * 1000 + 12) // RATE for i in range(COUNT)], 'Unexpected input PTS')
    return clocks


def selected(ref):
    # Compact both streams identically. Only controls have access to the edit list.
    return (f"[0:v]select='{ref}',setpts=N/({RATE}*TB)[r];"
            f"[1:v]select='{KEEP_OUT}',setpts=N/({RATE}*TB)[d];[d][r]")


def measure(folder, ff, label, prefix, count, reverse=False):
    first, second = INPUTS[::-1] if reverse else INPUTS
    graph = prefix + ('libvmaf=model=version=vmaf_v0.6.1:n_threads=2:'
                      f'log_fmt=json:log_path={label}.json[v]')
    log = run(folder, ff, '-nostdin', '-hide_banner', '-nostats', '-xerror',
              '-i', first, '-i', second, '-filter_complex', graph,
              '-map', '[v]', '-f', 'null', '-').stderr.decode(errors='replace')
    result = json.loads((folder / (label + '.json')).read_text())
    values = [row['metrics']['vmaf'] for row in result['frames']]
    check([row['frameNum'] for row in result['frames']] == list(range(count)),
          f'{label}: unexpected VMAF frame sequence')
    check(all(map(math.isfinite, values)), f'{label}: nonfinite VMAF')
    check(abs(statistics.mean(values) - result['pooled_metrics']['vmaf']['mean']) < 0.000002,
          f'{label}: inconsistent VMAF mean')
    pairs = [tuple(map(int, row)) for row in PAIR.findall(log)]
    check(len(pairs) == log.count(' reference_pts='), f'{label}: unparsed pair')
    print(f'{label:23} {len(values):3} frames   VMAF {statistics.mean(values):.4f}')
    return values, pairs


def demo(folder, ff, cli, control_only):
    check(not folder.exists(), 'Choose a new output directory')
    folder.mkdir(parents=True)
    clocks = generate(folder)
    n = len(TRUTH)
    scores = {}
    for name, graph, size in [('timestamps', '[1:v][0:v]', COUNT),
                              ('same_delivery', selected(KEEP_OUT), n),
                              ('known_edit', selected(KEEP_REF), n)]:
        scores[name], _ = measure(folder, ff, name, graph, size)
    distances = {}
    if not control_only:
        for rev in (False, True):
            a, b = (1, 0) if rev else (0, 1)
            expected = [(p[a], p[b]) for p in TRUTH]
            for mode, spec in FILTERS.items():
                label = mode + ('_reverse' if rev else '')
                # libvmaf always takes distorted video first, even on reverse runs.
                pads = '[a][b]' if rev else '[b][a]'
                values, rows = measure(folder, ff, label, f'[0:v][1:v]{spec}[a][b];' + pads, n, rev)
                check([(i, j) for _, i, j, *_ in rows] == expected,
                      f'{label}: wrong or missing pair')
                for k, (idx, i, j, dist, left, right) in enumerate(rows):
                    check((idx, left, right) == (k, clocks[a][i], clocks[b][j]),
                          f'{label}: incorrect index or input PTS at {k}')
                check(max(abs(x-y) for x, y in zip(values, scores['known_edit'])) <= 0.000002,
                      f'{label}: per-frame VMAF differs from the independent edit')
                scores[label] = values
                ds = [p[3] for p in rows]
                if rev:
                    check(ds == distances[mode], f'{mode}: asymmetric distances')
                else:
                    distances[mode] = ds
            if cli:
                report = json.loads(run(folder, cli, *FLAGS, INPUTS[a], INPUTS[b]).stdout)
                check(report['pairs'] == [[i, j, d] for (i, j), d in zip(expected, distances['framealign'])],
                      'CLI and Rust filter disagree')
                for side, index in [('left', a), ('right', b)]:
                    check(report[side + '_timing']['pts_us'] == [t * 1000 for t in clocks[index]],
                          f'CLI {side} timestamps disagree')
    with (folder / 'frames.csv').open('w', newline='') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerow(['delivery', 'delivery_ms', 'reference', 'reference_ms',
                         'timestamp_vmaf', 'same_delivery_vmaf', 'known_edit_vmaf',
                         *[key + '_vmaf' for key in distances],
                         *[key + '_distance' for key in distances]])
        k = 0
        for j, i in enumerate(ORDER):
            values = [j, clocks[1][j], i, clocks[0][i] if i is not None else None,
                      scores['timestamps'][j]]
            if i is None:
                writer.writerow(values + [None] * (2 + 2 * len(distances)))
                continue
            writer.writerow(values + [scores[key][k] for key in ('same_delivery', 'known_edit', *distances)]
                            + [ds[k] for ds in distances.values()])
            k += 1
    summary = dict(libvmaf=json.loads((folder / 'known_edit.json').read_text())['version'],
                   model='vmaf_v0.6.1', reference_frames=COUNT, delivery_frames=len(ORDER),
                   shared=n, missing_reference=[i for i in range(COUNT) if i not in ORDER],
                   inserted_delivery=[j for j, i in enumerate(ORDER) if i is None],
                   aligned_both_orders=list(distances), cli_checked=bool(cli),
                   scores={k: dict(frames=len(v), mean=round(statistics.mean(v), 6))
                           for k, v in scores.items()})
    (folder / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('Controls only. No automatic alignment tested.' if control_only else
          f'PASS  {n}/{n} shared pairs, zero wrong in both orders. Both filters match the known edit.')
    print('Unscored pictures remain missing or inserted. See frames.csv and summary.json.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path, help='new directory for generated inputs, map and VMAF logs')
    p.add_argument('--ffmpeg', help='patched FFmpeg executable, default ffmpeg-phalign')
    p.add_argument('--cli', help='also check standalone FrameAlign bridge.10')
    p.add_argument('--control-only', action='store_true', help='use ordinary FFmpeg with libvmaf')
    args = p.parse_args()
    if args.control_only and args.cli:
        p.error('--cli needs the paired filters')
    binary = args.ffmpeg or ('ffmpeg' if args.control_only else 'ffmpeg-phalign')
    demo(args.folder.resolve(), exe(binary), exe(args.cli) if args.cli else None, args.control_only)
