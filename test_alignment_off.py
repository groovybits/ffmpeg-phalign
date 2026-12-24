# Copyright (c) 2026 Christi Kennedy
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exercise unmeasured frame-order pairing without a decoder or external clips."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

SIZE = 32 * 32 * 3 // 2


def run(ff, root, left, right, options='alignment=off:gap_spans=1', *, reject=False,
        annotate=False, limit_b=False, first_empty=False):
    base = [ff, '-hide_banner', '-nostdin', '-nostats', '-y', '-xerror']
    for name, samples, rate in [('a', left, 24), ('b', right, 30)]:
        (root / name).write_bytes(samples)
        base += ['-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '32x32',
                 '-r', str(rate), '-i', name]
    a = 'select=0' if first_empty else 'null'
    if annotate:
        a += ',metadata=mode=add:key=lavfi.phalign.distance:value=23'
        a += ',metadata=mode=add:key=lavfi.phalign.sadd_match:value=1'
        a += ',metadata=mode=add:key=test.tag:value=keep'
    graph = f'[0:v]{a}[ref];[1:v]setpts=PTS+7[enc];[ref][enc]framealign'
    if options:
        graph += '=' + options
    graph += '[x][y];[x]metadata=mode=print:file=a.meta[out0];[y]'
    if limit_b:
        graph += 'trim=end_frame=1,'
    graph += 'metadata=mode=print:file=b.meta[out1]'
    cmd = [*base, '-filter_complex', graph]
    for i, label in enumerate(('a', 'b')):
        cmd += ['-map', f'[out{i}]', '-fps_mode', 'passthrough', '-c:v', 'rawvideo',
                '-threads', '1', '-f', 'rawvideo', label + '.out']
    proc = subprocess.run(cmd, cwd=root, capture_output=True, timeout=30)
    log = proc.stderr.decode()
    if reject:
        assert proc.returncode and 'alignment=off requires framealign' in log, log[-1000:]
        return
    assert proc.returncode == 0, log[-1000:]
    if 'alignment=off' not in options:
        return [(root / (k + '.out')).read_bytes() for k in ('a', 'b')], re.findall(
            r'pair=\d+ reference=\d+ candidate=\d+ distance=\d+', log)
    assert 'distance=' not in log and 'matched=' not in log
    na, nb = (0 if first_empty else len(left) // SIZE), len(right) // SIZE
    paired = min(na, nb)
    cap = re.search(r'max_pairs=(\d+)', options)
    emit = min(paired, int(cap[1])) if cap else paired
    assert f'reference_count={na} candidate_count={nb} paired={paired} dispatched={emit} omitted={paired-emit} reference_tail={na-paired} candidate_tail={nb-paired}' in log, log[-900:]
    if na != nb and 'gap_spans=1' in options:
        assert f'gap_span position=tail left=[{paired},{na}) right=[{paired},{nb})' in log
    for side, data in [('a', left), ('b', right)]:
        count = min(emit, 1) if side == 'b' and limit_b else emit
        assert (root / (side + '.out')).read_bytes() == data[:count * SIZE]
        text = (root / (side + '.meta')).read_text()
        assert 'lavfi.phalign.distance' not in text and 'sadd_match' not in text
        assert text.count('lavfi.phalign.source=index\n') == count
        assert text.count('lavfi.phalign.measured=0\n') == count
        assert text.count('lavfi.phalign.alignment=off\n') == count
        for key, shift in [('pair', 0), ('reference', 0), ('candidate', 0),
                           ('reference_pts', 0), ('candidate_pts', 7)]:
            actual = re.findall(r'lavfi\.phalign\.' + key + r'=(\d+)', text)
            assert list(map(int, actual)) == list(range(shift, count + shift)), (side, key, actual[:4])
        if annotate and side == 'a':
            assert text.count('test.tag=keep\n') == count


def main(ff, root):
    a = b''.join(bytes([16 + i]) * SIZE for i in range(8))
    b = b''.join(bytes([210 - i]) * SIZE for i in range(5))
    run(ff, root, a, b, annotate=True)
    run(ff, root, b, a, 'alignment=off:max_pairs=2:gap_spans=1')
    run(ff, root, a, b, first_empty=True)
    run(ff, root, a, b, limit_b=True)
    run(ff, root, a * 257, b * 411)
    for flag in ('relock', 'cli_defaults', 'file_recovery', 'scenes', 'trace_gaps',
                 'regional_recovery', 'timeline_events', 'cadence_report'):
        run(ff, root, a, b, 'alignment=off:' + flag + '=1', reject=True)
    # The quality filter may score unrelated frames. The alignment adapter
    # must never claim to have identified them.
    args = [ff, '-hide_banner', '-nostdin', '-nostats', '-xerror']
    for src in ('a', 'b'):
        args += ['-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '32x32', '-i', src]
    graph = '[0:v][1:v]framealign=alignment=off[ref][enc];[enc][ref]psnr[quality]'
    psnr = subprocess.run([*args, '-filter_complex', graph, '-map', '[quality]', '-f', 'null', '-'],
                          cwd=root, check=True, capture_output=True, timeout=30)
    assert b'PSNR' in psnr.stderr and b'measured=0' in psnr.stderr
    assert b'distance=' not in psnr.stderr and b'matched=' not in psnr.stderr
    assert run(ff, root, a, b, '') == run(ff, root, a, b, 'alignment=on')
    print('Position pairing verified on both outputs, including unequal tails, empty input,')
    print('output limits, early sink EOF, metadata, >2048 pairs, conflicting settings and defaults.')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit('Usage: python3 test_alignment_off.py /path/to/ffmpeg')
    with tempfile.TemporaryDirectory() as folder:
        main(Path(sys.argv[1]).resolve(strict=True), Path(folder))
