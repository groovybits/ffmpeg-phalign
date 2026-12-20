"""Compare the native, standalone and Rust-backed FFmpeg paths on public generated cases."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np


def run(args, data=None, allowed=(0,)):
    p = subprocess.run(args, input=data, capture_output=True, timeout=90)
    if p.returncode not in allowed:
        raise RuntimeError(p.stderr.decode(errors='replace')[-500:])
    return p


def edits():
    data = run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=24',
                '-frames:v', '144', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-']).stdout
    frames = np.frombuffer(data, np.uint8).reshape(144, -1)
    if len(set(map(bytes, frames))) != 144:
        raise ValueError('Repeated synthetic frame')
    left = frames[:120]
    yield 'identity', left, left
    for length in (4, 24):
        yield f'insert_{length}', left, np.concatenate([left[:48], frames[120:120+length], left[48:]])
    for ratio in (2, 3):
        right = left.copy()
        x, y = left[48:72].astype('uint16'), left[49:73].astype('uint16')
        right[48:72] = (ratio*x + (4-ratio)*y + 2)//4
        yield f'blend_{ratio*25}', left, right
    yield 'disjoint', left[::2], left[1::2]


def cases(generated):
    for name, a, b in edits():
        ids = {bytes(frame): i for i, frame in enumerate(a)}
        truth = {(ids[bytes(f)], j) for j, f in enumerate(b) if bytes(f) in ids}
        yield 'edits', name, a, b, truth, '12' if name == 'disjoint' else '24', (24,)
    yield from generated.cases()


def encode(path, frames, size, rate, crf=None):
    codec = ['ffv1'] if crf is None else ['libx264', '-preset', 'veryfast', '-crf', str(crf)]
    run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-f', 'rawvideo', '-pix_fmt', 'yuv420p',
         '-s', size, '-r', rate, '-i', '-', '-an', '-c:v', *codec, '-threads', '2',
         '-fps_mode', 'passthrough', path], frames.tobytes())


def filters(binary, graph, a, b):
    p = run([binary, '-xerror', '-nostdin', '-hide_banner', '-nostats', '-threads', '2',
             '-i', a, '-threads', '2', '-i', b, '-filter_complex', f'[0:v][1:v]{graph}[r][c]',
             '-map', '[r]', '-map', '[c]', '-f', 'null', '-'])
    matches = re.findall(rb'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+)', p.stderr)
    rows = [list(map(int, r)) for r in matches]
    if [r[0] for r in rows] != list(range(len(rows))) or len(rows) != p.stderr.count(b'pair='):
        raise ValueError('Incomplete pair log')
    if graph.startswith('phalign') and p.stderr.count(b'observed side=') != 2:
        raise ValueError('Missing native summary')
    return [r[1:] for r in rows], p.stderr


def measure(ff, cli, a, b, enhanced=False, context=False):
    flags = ['--phash', 'mean64', '--temporal', '--sadd', '--check-mixes', '--recover-overlays', '--relock']
    graph = 'framealign=relock=1'
    if context:
        flags.append('--context')
        graph += ':context=1'
    if enhanced:
        flags.extend(['--texture', '--blend-guard'])
        graph += ':texture=1:blend_guard=1'
    expected = json.loads(run([cli, *flags, a, b], allowed=(0, 2)).stdout)
    pairs, log = filters(ff, graph, a, b)
    summary = re.findall(rb'framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)', log)
    assert len(summary) == 1 and list(map(int, summary[0])) == [
        expected[k] for k in ('left_count', 'right_count', 'matched_count')]
    steps = [list(map(int, r)) for r in re.findall(rb'steps=(\d+),(\d+),(\d+)', log)]
    assert expected['pairs'] == pairs and expected['matched_steps'] == steps
    result = {'shared': {(i, j) for i, j, _ in pairs}}
    for window in (8, 32):
        rows, _ = filters(ff, f'phalign=window={window}:sadd=1', a, b)
        assert all(x[0] < y[0] and x[1] < y[1] for x, y in zip(rows, rows[1:]))
        assert all(0 <= i < expected['left_count'] and 0 <= j < expected['right_count'] for i, j, _ in rows)
        result[f'native{window}'] = {(i, j) for i, j, _ in rows}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ffmpeg', type=Path)
    parser.add_argument('framealign', type=Path)
    parser.add_argument('generated_cases', type=Path, help='FrameAlign phase branch containing phase_review.py')
    parser.add_argument('--json', type=Path)
    parser.add_argument('--enhanced', action='store_true', help='Enable texture recovery and blend guard in both paths')
    parser.add_argument('--context', action='store_true', help='Check motion before and after a candidate')
    args = parser.parse_args()
    ff, cli = args.ffmpeg.resolve(strict=True), args.framealign.resolve(strict=True)
    sys.path.insert(0, str(args.generated_cases.resolve(strict=True)))
    import phase_review
    results = []
    for group, case, left, right, truth, fps, levels in cases(phase_review):
        size = '320x180' if group == 'edits' else '288x162'
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp)/'ref.mkv'
            encode(ref, left, size, fps)
            for crf in levels:
                dst = Path(tmp)/f'{crf}.mkv'
                encode(dst, right, size, fps, crf)
                forward, reverse = measure(ff, cli, ref, dst, args.enhanced, args.context), measure(ff, cli, dst, ref, args.enhanced, args.context)
                row = dict(group=group, case=case, crf=crf, eligible=len(truth))
                for mode, pairs in forward.items():
                    assert pairs == {(j, i) for i, j in reverse[mode]}, (case, crf, mode)
                    row[mode] = dict(correct=len(pairs & truth), wrong=len(pairs - truth))
                print(group, case, crf, row['shared'], flush=True)
                results.append(row)
    print(len(results), 'cases and', sum(r['eligible'] for r in results), 'eligible pairs')
    for mode in ('native8', 'native32', 'shared'):
        print(mode, {k: sum(r[mode][k] for r in results) for k in ('correct', 'wrong')})
    if args.json:
        with args.json.open('x') as target:
            json.dump(results, target, indent=2)
            target.write('\n')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
