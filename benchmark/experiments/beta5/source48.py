# SPDX-License-Identifier: LGPL-2.1-or-later
"""Separate diagnostic. Measure omissions when both clips start from a 48 fps master."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from edited_quality import oracle, require, vmaf


def make(folder, c):
    raw = ['-pix_fmt', 'yuv420p', '-threads', '1', '-f', 'rawvideo', 'pipe:1']
    master = c._pictures(c._ff('-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=48:duration=2',
                               *raw), 96)
    require(len(set(master)) == 96, 'Master contains repeats')

    def encode(path, frames, fps, crf):
        c._ff('-f', 'rawvideo', '-pixel_format', 'yuv420p', '-video_size', '640x360',
              '-framerate', str(fps), '-i', 'pipe:0', '-an', '-c:v', 'libx264', '-crf', str(crf),
              '-threads', '1', path, data=b''.join(frames))

    a, b = folder / 'a.mp4', folder / 'b.mp4'
    encode(a, master[::2], 24, 13)
    pictures = c._pictures(c._ff('-threads', '1', '-i', a, *raw), 48)
    truth = c.CLEAN[:30] + [None] + c.CLEAN[30:]
    require(master[47] not in pictures, 'Odd master picture unexpectedly present')
    encode(b, [pictures[i] if i is not None else master[47] for i in truth], 30, 16)
    return a, b, [(i, truth.index(i)) for i in range(48)]


def diagnose(checker, c, folder, builds):
    a, b, expected = make(folder, c)
    results = {}
    for tag, build in builds.items():
        for profile in ('file', 'regional'):
            opts = ('texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1:'
                    'trace_gaps=1:file_recovery=1:cadence_recovery=1')
            if profile == 'regional':
                opts += ':regional_recovery=1'
            for reverse in (False, True):
                inputs = (b, a) if reverse else (a, b)
                direction = 'reverse' if reverse else 'forward'
                key = f'{tag}/{profile}/{direction}'
                actual = [(i, j) for i, j, _ in checker.run(build, *inputs, True, profile)['pairs']]
                rows = [(j, i) for i, j in actual] if reverse else actual
                judged = {i for i, j in rows}
                # Strict first-occurrence truth for every scored source identity.
                target = [p for p in expected if p[0] in judged]
                require(rows == target and {(23, 29), (24, 31)} <= set(rows), key + ' wrong slot')
                _, scores = vmaf(build, folder, (a, b), oracle(target), len(target))
                pads = '[a][b]' if reverse else '[b][a]'
                prefix = f'[0:v][1:v]framealign={opts}[a][b];' + pads
                graph, observed = vmaf(build, folder, inputs, prefix, len(target))
                delta = max(abs(x-y) for x, y in zip(observed, scores, strict=True))
                require(graph == actual and delta <= 0.000002, key + ' wrong VMAF output')
                missed = sorted(set(expected) - set(target))
                results[key] = dict(eligible=len(expected), scored=len(target), omitted=missed,
                                    max_abs_vmaf_error=delta)
                if reverse:
                    require(missed == results[f'{tag}/{profile}/forward']['omitted'], key + ' asymmetry')
                if tag == 'trial':
                    old = results[f'baseline/{profile}/{direction}']['omitted']
                    require(set(missed) <= set(old), key + ' lost a prior pair')
                print(key, results[key], flush=True)
    return results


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
        rows = diagnose(run, controls, Path(work), builds)
    args.out.write_text(json.dumps(rows, indent=2) + '\n')


if __name__ == '__main__':
    main()
