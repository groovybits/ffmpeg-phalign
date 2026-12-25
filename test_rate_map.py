# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test both output pads of the Rust-backed FFmpeg rate mapper on synthetic pictures."""
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile


def exercise(ff, root, decks, options, *, reject=None, trim=None):
    cmd = [ff, '-nostdin', '-hide_banner', '-nostats', '-xerror', '-y']
    for k, (frames, rate) in enumerate(decks):
        (root / f'in{k}').write_bytes(b''.join(frames))
        cmd += ['-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '32x32',
                '-framerate', str(rate), '-i', f'in{k}']
    graph = f'[0:v][1:v]framealign={options}[a][b]'
    for k, pad in enumerate('ab'):
        graph += f';[{pad}]'
        if trim == k:
            graph += 'trim=end_frame=1,'
        graph += f'metadata=mode=print:file=meta{k}[out{k}]'
    cmd += ['-filter_complex', graph]
    for k in range(2):
        cmd += ['-map', f'[out{k}]', '-fps_mode', 'passthrough', '-threads', '1',
                '-c:v', 'rawvideo', '-f', 'rawvideo', f'out{k}']
    run = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=30)
    if reject:
        assert run.returncode > 0 and reject in run.stderr, run.stderr[-1200:]
        return
    assert run.returncode == 0, run.stderr[-1200:]
    pairs = [tuple(map(int, row)) for row in re.findall(
        r'\bpair=\d+ reference=(\d+) candidate=(\d+) distance=\d+', run.stderr)]
    for k, (frames, _) in enumerate(decks):
        delivered = pairs[:1] if k == trim else pairs
        assert (root / f'out{k}').read_bytes() == b''.join(frames[p[k]] for p in delivered)
        text = (root / f'meta{k}').read_text()
        for key, expected in [('pair', range(len(delivered))),
                              ('reference', [p[0] for p in delivered]),
                              ('candidate', [p[1] for p in delivered]),
                              ('reference_pts', [p[0] for p in delivered]),
                              ('candidate_pts', [p[1] for p in delivered])]:
            actual = re.findall(r'lavfi\.phalign\.' + key + r'=(\d+)', text)
            assert list(map(int, actual)) == list(expected), (k, key, actual)
    return pairs, run.stderr


def main(ff, root):
    rng = random.Random(725)
    originals = [bytes(rng.randrange(16, 236) for _ in range(1024)) + bytes([128]) * 512
                 for _ in range(24)]
    doubled = [frame for frame in originals for _ in range(2)]
    inputs = [(originals, 30), (doubled, 60)]
    enabled = 'file_recovery=1:rate_map=1'
    reports = ':gap_spans=1:timeline_events=1:cadence_report=1:trace_gaps=1:scenes=1'
    for step in (1, -1):
        decks = inputs[::step]
        expected = [(j // 2, j)[::step] for j in range(len(doubled))]
        baseline, _ = exercise(ff, root, decks, 'file_recovery=1')
        disabled, _ = exercise(ff, root, decks, 'file_recovery=1:rate_map=0')
        assert baseline == disabled
        assert all(i < x and j < y for (i, j), (x, y) in zip(baseline, baseline[1:]))
        actual, log = exercise(ff, root, decks, enabled + reports)
        assert actual == expected, (step, actual)
        assert 'gap_span position=' not in log and '"kind":"pair_step"' in log
        assert 'gap_hints=' in log and 'scene side=' in log
        # Stop halfway through a repeated picture, leaving the full map intact.
        prefix, log = exercise(ff, root, decks, enabled + reports + ':max_pairs=7')
        assert prefix == expected[:7] and 'gap_span position=' not in log
        assert 'pair_output limit=7 available=48 planned=7 omitted=41' in log
        # Each output must keep going if the other consumer ends early.
        for pad in (0, 1):
            actual, _ = exercise(ff, root, decks, enabled, trim=pad)
            assert actual == expected
    exercise(ff, root, inputs, 'rate_map=1', reject='rate_map requires file_recovery')
    for conflict in ('regional_recovery', 'cadence_recovery', 'cli_defaults'):
        exercise(ff, root, inputs, enabled + ':' + conflict + '=1',
                 reject='rate_map requires file_recovery')
    exercise(ff, root, inputs, enabled + ':alignment=off', reject='alignment=off requires')
    exercise(ff, root, inputs, enabled + ':relock=1', reject='Choose file_recovery or relock')
    print('Verified both inputs, repeated pictures, metadata, output caps, early EOF and conflicts.')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit('Usage: python3 test_rate_map.py /path/to/ffmpeg')
    with tempfile.TemporaryDirectory() as folder:
        main(Path(sys.argv[1]).resolve(strict=True), Path(folder))
