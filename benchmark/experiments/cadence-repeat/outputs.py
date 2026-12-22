# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify the ordered FFmpeg decisions and pixels on both framealign outputs."""
from pathlib import Path
import re
import subprocess


def _frames(ff, a, b, options=None):
    # Decode independently of the filter for the source fingerprints. Preserve
    # every frame even when input rates differ or the filter retimes its pins.
    cmd = [ff, '-nostdin', '-hide_banner', '-nostats', '-xerror',
           '-filter_complex_threads', '1']
    for path in (a, b):
        cmd += ['-protocol_whitelist', 'file,pipe', '-threads', '1', '-i', path]
    if options is None:
        cmd += ['-map', '0:v:0', '-map', '1:v:0']
    else:
        cmd += ['-filter_complex', f'[0:v:0][1:v:0]framealign={options}[a][b]',
                '-map', '[a]', '-map', '[b]']
    cmd += ['-fps_mode', 'passthrough', '-enc_time_base', 'filter', '-threads:v', '1',
            '-c:v', 'rawvideo', '-pix_fmt', '+yuv420p', '-f', 'framehash',
            '-hash', 'sha256', 'pipe:1']
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    if proc.returncode:
        stage = 'source decode' if options is None else 'framealign'
        raise RuntimeError(f'FFmpeg {stage} exited {proc.returncode}')
    lines = proc.stdout.splitlines()
    # Empty matches still produce two stream headers and no frame payloads.
    if (b'#hash: SHA256' not in lines or b'#codec_id 0: rawvideo' not in lines
            or b'#codec_id 1: rawvideo' not in lines):
        raise RuntimeError('Expected two raw video streams in framehash')
    frames = [[], []]
    for line in lines:
        if line.startswith(b'#'):
            continue
        fields = [s.strip() for s in line.split(b',')]
        if (len(fields) < 6 or fields[0] not in (b'0', b'1')
                or not re.fullmatch(rb'[0-9a-f]{64}', fields[5])):
            raise RuntimeError('Malformed framehash record')
        frames[int(fields[0])].append((int(fields[4]), fields[5]))
    return frames, proc.stderr.decode(errors='replace')


def check(ff: Path, a: Path, b: Path, options: str, pairs: list[list[int]]) -> None:
    """Check both YUV420p pins against zero-based Rust [left, right, distance] rows."""
    source, _ = _frames(ff, a, b)
    output, log = _frames(ff, a, b, options)
    summary = re.findall(r'framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)', log)
    counts = [len(source[0]), len(source[1]), len(pairs)]
    if not all(source) or [list(map(int, row)) for row in summary] != [counts]:
        raise RuntimeError(f'Expected one framealign summary with counts {counts}, got {summary}')
    rows = re.findall(r'\bpair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+)\b', log)
    if len(rows) != len(pairs) or any(len(pin) != len(pairs) for pin in output):
        raise RuntimeError(f'Expected {len(pairs)} pairs, logged {len(rows)}, '
                           f'output counts {list(map(len, output))}')
    for n, (pair, row) in enumerate(zip(pairs, rows)):
        if list(map(int, row)) != [n, *pair]:
            raise RuntimeError(f'Pair {n} expected {pair}, got log row {row}')
        for side in (0, 1):
            index = pair[side]
            if not 0 <= index < counts[side] or (n and index <= pairs[n-1][side]):
                raise RuntimeError(f'Invalid source index {index} on pin {side} at pair {n}')
            if output[side][n] != source[side][index]:
                raise RuntimeError(f'Pixel mismatch on pin {side} at pair {n}, frame {index}')
