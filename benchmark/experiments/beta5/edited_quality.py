# SPDX-License-Identifier: LGPL-2.1-or-later
"""24 to 30 fps edits. Compare each accepted VMAF sample with a pre-encode oracle."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def scenarios(folder, checker, c):
    _, a, b, clean = checker.clean(folder, 'target')
    require(Counter(Counter(clean).values()) == {1: 36, 2: 12}, 'Changed clean cadence')
    yield 'clean', a, b, clean, []
    raw = ['-pix_fmt', 'yuv420p', '-threads', '1', '-f', 'rawvideo', 'pipe:1']
    pictures = c._pictures(c._ff('-threads', '1', '-i', a, *raw), 48)
    ids = {f: i for i, f in enumerate(pictures)}
    require(len(ids) == 48, 'Expected unique source pictures')
    foreign = c._pictures(c._ff(*c._clip('testsrc'), *raw), 48)
    # A separate pattern generator running at 48 fps creates a single lookalike.
    other = c._pictures(c._ff('-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=48:duration=2',
                              *raw), 96)
    alt = [4*k+i for k in range(12) for i in (0, 1, 2, 2, 3)]
    # Borders specify the last and first real deliveries around an edit.
    for label, truth, insert, borders in [
        ('cut', clean[:25] + clean[30:], [], [24, 25]),
        ('alternate', alt, [], []),
        ('phase_change', clean[:30] + alt[30:], [], [29, 30]),
        ('insert', clean[:30] + [None]*5 + clean[30:], foreign[:5], [29, 35]),
        ('cut_phase_insert', clean[:25] + [None]*5 + alt[30:], foreign[:5], [24, 30]),
        ('synthetic_48', clean[:30] + [None] + clean[30:], [other[47]], [29, 31]),
    ]:
        it = iter(insert)
        frames = [pictures[i] if i is not None else next(it) for i in truth]
        require([ids.get(f) for f in frames] == truth, label + ' unexpected picture before encoding')
        dest = folder / (label + '.mp4')
        c._ff('-f', 'rawvideo', '-pixel_format', 'yuv420p', '-video_size', '640x360',
              '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264', '-crf', '16',
              '-threads', '1', dest, data=b''.join(frames))
        yield label, a, dest, truth, borders


def vmaf(build, folder, inputs, prefix, expected):
    graph = prefix + 'libvmaf=n_threads=2:log_fmt=json:log_path=scores.json[out]'
    cmd = [build / 'ffmpeg', '-nostdin', '-xerror', '-hide_banner', '-nostats',
           '-i', inputs[0], '-i', inputs[1], '-filter_complex', graph,
           '-map', '[out]', '-f', 'null', '-']
    log = subprocess.run(cmd, cwd=folder, stderr=subprocess.PIPE, check=True,
                         text=True, timeout=120).stderr
    records = json.loads((folder / 'scores.json').read_text())['frames']
    values = [row['metrics']['vmaf'] for row in records]
    require([row['frameNum'] for row in records] == list(range(expected))
            and all(map(math.isfinite, values)), 'Unexpected VMAF output')
    pairs = re.findall(r'\bpair=\d+ reference=(\d+) candidate=(\d+) distance=\d+', log)
    return [(int(i), int(j)) for i, j in pairs], values


def oracle(rows):
    def selected(k):
        return '+'.join(f'eq(n,{row[k]})' for row in rows)
    return (f"[0:v]select='{selected(0)}',settb=1/24,setpts=N[r];"
            f"[1:v]select='{selected(1)}',settb=1/24,setpts=N[d];[d][r]")


def verify(checker, builds, folder, label, a, b, truth, borders):
    ids = sorted(set(truth) - {None})
    expected = [(i, truth.index(i)) for i in ids]
    bounds = [(truth[j], j) for j in borders]
    require(set(bounds) <= set(expected), label + ' invalid boundary')
    repeats = [j for j, i in enumerate(truth) if i is not None and truth.index(i) != j]
    generated = [j for j, i in enumerate(truth) if i is None]
    options = ('texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1:'
               'trace_gaps=1:file_recovery=1:cadence_recovery=1')
    deltas = {}
    for tag, build in builds.items():
        _, target = vmaf(build, folder, (a, b), oracle(expected), len(expected))
        for profile in ('file', 'regional'):
            opts = options + (':regional_recovery=1' if profile == 'regional' else '')
            for reverse in (False, True):
                inputs = (b, a) if reverse else (a, b)
                direction = 'reverse' if reverse else 'forward'
                key = f'{tag}/{profile}/{direction}'
                wanted = [(j, i) for i, j in expected] if reverse else expected
                result = checker.run(build, *inputs, True, profile)
                actual = [(i, j) for i, j, _ in result['pairs']]
                require(actual == wanted, f'{label} {key} missing {sorted(set(wanted)-set(actual))}'
                        f' wrong {sorted(set(actual)-set(wanted))}')
                # Keep the distorted picture on the first input of libvmaf in either order.
                pads = '[a][b]' if reverse else '[b][a]'
                prefix = f'[0:v][1:v]framealign={opts}[a][b];' + pads
                pairs, scores = vmaf(build, folder, inputs, prefix, len(expected))
                require(pairs == wanted, f'{label} {key} VMAF graph used another map')
                delta = max(abs(x-y) for x, y in zip(scores, target, strict=True))
                require(delta <= 0.000002, f'{label} {key} VMAF delta {delta}')
                deltas[key] = delta
    print(label, len(expected), 'pairs', len(repeats), 'repeats excluded',
          len(generated), 'insertions excluded', bounds, 'max delta', max(deltas.values()), flush=True)
    return dict(name=label, slots=len(truth), scores=len(expected), withheld_copies=repeats,
                withheld_generated=generated, boundary_pairs=bounds, max_abs_vmaf_error=deltas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('baseline', 'trial', 'out'):
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--checker', type=Path, default=Path(__file__).resolve().parents[1] / 'cadence-repeat')
    args = parser.parse_args()
    require((args.checker / 'run.py').is_file(), 'Expected cadence-repeat checker')
    sys.path.insert(0, str(args.checker.resolve()))
    import controls
    import run
    builds = dict(baseline=args.baseline.resolve(), trial=args.trial.resolve())
    with TemporaryDirectory() as work:
        folder = Path(work)
        rows = [verify(run, builds, folder, *case) for case in scenarios(folder, run, controls)]
    args.out.write_text(json.dumps(rows, indent=2) + '\n')


if __name__ == '__main__':
    main()
