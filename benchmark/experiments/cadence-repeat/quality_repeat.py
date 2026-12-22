# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify that a 24 to 30 fps cadence scores each original exactly once."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import math
import re
import subprocess

import run


def vmaf(build, folder, inputs, label, prefix):
    graph = prefix + f'libvmaf=n_threads=2:log_fmt=json:log_path={label}.json[out]'
    log = subprocess.run(
        [build / 'ffmpeg', '-nostdin', '-xerror', '-hide_banner', '-nostats',
         '-i', inputs[0], '-i', inputs[1], '-filter_complex', graph, '-map', '[out]', '-f', 'null', '-'],
        cwd=folder, stderr=subprocess.PIPE, check=True, text=True, timeout=120).stderr
    data = json.loads((folder / (label + '.json')).read_text())['frames']
    values = [row['metrics']['vmaf'] for row in data]
    if [row['frameNum'] for row in data] != list(range(48)) or not all(map(math.isfinite, values)):
        raise RuntimeError('Expected one finite VMAF sample per original')
    pairs = re.findall(r'\bpair=\d+ reference=(\d+) candidate=(\d+) distance=\d+', log)
    return [(int(i), int(j)) for i, j in pairs], values


def verify(build, folder):
    _, a, b, truth = run.clean(folder, 'target')
    counts = Counter(truth)
    if Counter(counts.values()) != {1: 36, 2: 12}:
        raise RuntimeError('Changed 24 to 30 fps control')
    unique = [(i, truth.index(i)) for i in range(48) if counts[i] == 1]
    expected = [(i, truth.index(i)) for i in range(48)]
    repeats = [j for j, i in enumerate(truth) if truth.index(i) != j]
    # The oracle is derived before compression and has no access to matcher output.
    skip = '+'.join(f'eq(n,{j})' for j in repeats)
    oracle = f"[1:v]select='not({skip})',setpts=N/(24*TB)[d];[0:v]setpts=N/(24*TB)[r];[d][r]"
    _, values = vmaf(build, folder, (a, b), 'oracle', oracle)
    opts = ('texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1:'
            'trace_gaps=1:file_recovery=1:cadence_recovery=1')
    for reverse in (False, True):
        inputs = (b, a) if reverse else (a, b)
        direction = 'reverse' if reverse else 'forward'
        pads = '[a][b]' if reverse else '[b][a]'
        for flag, actual in ((False, unique), (True, expected)):
            result = run.run(build, *inputs, flag, 'file')
            rows = [(j, i) if reverse else (i, j) for i, j, _ in result['pairs']]
            if rows != actual:
                raise RuntimeError(f'Unexpected CLI or filter output for {direction}, cadence={flag}')
        graph = f'[0:v][1:v]framealign={opts}[a][b];' + pads
        pairs, scores = vmaf(build, folder, inputs, direction, graph)
        if [(j, i) if reverse else (i, j) for i, j in pairs] != expected:
            raise RuntimeError('Incorrect map in VMAF graph')
        delta = max(abs(x-y) for x, y in zip(scores, values, strict=True))
        if delta > 0.000002:
            raise RuntimeError('Per-picture VMAF differs from the pre-encode map')
        print(f'{direction}: 36 unique kept, 12 first copies added, 48 scores, maximum VMAF difference {delta:g}')
    print('Unscored delivery slots (zero-based)', repeats)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    with TemporaryDirectory() as temp:
        verify(parser.parse_args().build.resolve(), Path(temp))
