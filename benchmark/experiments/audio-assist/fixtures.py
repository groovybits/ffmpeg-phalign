# SPDX-License-Identifier: LGPL-2.1-or-later
"""Synthetic fixtures and adapter checks from beta_cases.py, beta_eval.py and
regional_verify.py in ffmpeg-phalign at 27f1cfb7a2287a58df4ec55cd24cd4199ebaaff2.
Only the original two 30-to-15 fps picture generators are used here.
"""
import json
import re
import subprocess
import wave

import numpy as np


COUNT, EXTRA, BLOCK = 90, 144, 1600
SOURCES = ('beacon', 'traffic')


def pictures(scene):
    """A tiny moving beacon on a fixed panel, or two textured layers sliding past."""
    y, x = np.indices((144, 256), dtype=np.int32)
    seed = 1509347 + SOURCES.index(scene)
    tile = (np.random.PCG64(seed).random_raw((48, 64)) % 126).astype('i4') + 53
    result = []
    for k in range(COUNT + EXTRA):
        # Both sources contain ordinary motion before and after the central edit.
        quiet = scene == 'beacon' and 12 <= k < 78
        t = 11 if quiet else k
        shift = np.where((x + y // 2) % 100 < 36, -3*t, 2*t)
        panel = tile[((y+t)//6) % 48, ((x+shift)//7) % 64]
        cx, cy = 16 + (3*k) % 220, 25 + abs(k % 138 - 69)
        dist = (x-cx)**2 + (y-cy)**2
        light = dist <= 20
        lum = np.where(light, np.where(dist < 7, 25, 229), panel)
        u = np.where(light, 64, 91+panel//5)
        v = np.where(light, 188, 156-panel//6)
        result.append(np.concatenate((lum.ravel(), u[::2, ::2].ravel(),
                                      v[::2, ::2].ravel())))
    assert len(set(map(bytes, result))) == len(result)
    return np.asarray(result, dtype='u1')


def invoke(command, payload=None, allowed=(0,)):
    result = subprocess.run(command, input=payload, capture_output=True, timeout=90)
    if result.returncode not in allowed:
        raise RuntimeError(' '.join(map(str, command)) + '\n' +
                           result.stderr.decode(errors='replace')[-4000:])
    return result


def encode(host, root, name, video, audio, crf, fps):
    path = root / (name + '.mkv')
    pcm = root / (name + '.wav')
    with wave.open(str(pcm), 'wb') as handle:
        handle.setparams((1, 2, 48000, 0, 'NONE', 'NONE'))
        handle.writeframes(audio.tobytes())
    invoke([host, '-v', 'error', '-n', '-f', 'rawvideo', '-s', '256x144',
            '-pix_fmt', 'yuv420p', '-r', str(fps), '-i', '-', '-i', pcm,
            '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-threads', '1',
            '-preset', 'veryfast', '-crf', str(crf), '-c:a', 'pcm_s16le', path],
           video.tobytes())
    check = invoke([host, '-v', 'error', '-nostdin', '-i', path,
                    '-map', '0:a:0', '-f', 's16le', '-'])
    assert check.stdout == audio.tobytes()
    return path


def decode(host, path):
    size = 256 * 144 * 3 // 2
    data = invoke([host, '-v', 'error', '-nostdin', '-threads', '1', '-i', path,
                   '-pix_fmt', 'yuv420p', '-fps_mode', 'passthrough', '-threads', '1',
                   '-f', 'rawvideo', '-']).stdout
    assert len(data) % size == 0
    return [data[k:k+size] for k in range(0, len(data), size)]


def aac_copy(host, probe, source, dest):
    def pts(path):
        result = invoke([probe, '-v', 'error', '-threads', '1', '-select_streams', 'v:0',
                         '-show_entries', 'frame=pts_time', '-of', 'json', path])
        return [f['pts_time'] for f in json.loads(result.stdout)['frames']]

    invoke([host, '-v', 'error', '-nostdin', '-i', source, '-c:v', 'copy',
            '-video_track_timescale', '1000', '-c:a', 'aac', '-threads', '1',
            '-b:a', '96k', dest])
    assert pts(source) == pts(dest)
    return dest


def check_graph(ff, paths, raw, report, assisted, out, clock, host):
    inputs = '[0:v][1:v]'
    node = 'framealign'
    suffix = '[r][c]'
    if assisted:
        inputs += '[0:a][1:a]'
        node = 'avalign'
        suffix += '[u][v]'
    graph = f'{inputs}{node}=regional_recovery={2 if clock else 1}:trace_gaps=1:file_recovery=1{suffix}'
    cmd = [ff, '-nostdin', '-nostats', '-xerror', '-y', '-v', 'info', '-filter_complex_threads', '1']
    for source in paths:
        cmd += ['-threads', '1', '-i', source]
    cmd += ['-filter_complex', graph]
    for lane in 'rc':
        cmd += ['-map', '[' + lane + ']', '-threads', '1', '-fps_mode', 'passthrough',
                '-c:v', 'rawvideo', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', out / lane]
    # Encoders cannot open an empty PCM stream. Probe the filter first
    # using sinks so a deliberately unlocked interval can still emit pictures.
    if assisted:
        probe = cmd.copy()
        probe[probe.index(graph)] += ';[u]ashowinfo,anullsink;[v]ashowinfo,anullsink'
        log = invoke(probe).stderr.decode(errors='replace')
        if 'lag_samples=' in log:
            for lane in 'uv':
                cmd += ['-map', '[' + lane + ']', '-f', 'f32le', out / lane]
            log = invoke(cmd).stderr.decode(errors='replace')
        else:
            assert 'Parsed_ashowinfo' not in log
    else:
        log = invoke(cmd).stderr.decode(errors='replace')
    matches = re.findall(r'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                         r'reference_pts=(-?\d+) candidate_pts=(-?\d+) steps=(\d+),(\d+),(\d+)', log)
    assert len(matches) == len(report['pairs']), (len(matches), len(report['pairs']), log[-500:])
    pts = [report[t + '_timing']['pts_us'] for t in ('left', 'right')]
    for k, row in enumerate(matches):
        n, i, j, bits, left, right, *steps = map(int, row)
        assert n == k and [i, j, bits] == report['pairs'][k]
        assert [left * 1000, right * 1000] == [pts[0][i], pts[1][j]]
        assert steps == report['matched_steps'][k]
    for k, lane in enumerate('rc'):
        with (out / lane).open('rb') as output:
            for pair in report['pairs']:
                expected = raw[k][pair[k]]
                assert output.read(len(expected)) == expected
            assert not output.read(1)
    gaps = re.findall(r'gap_hint reference=(\d+) candidate=(\d+)', log)
    assert [list(map(int, row)) for row in gaps] == [r[:2] for r in report['gap_hints']['rows']]
    reg = report['regional']
    summary = (f"regional_added={len(reg['added'])} replay_vetoes={reg['replay_vetoes']} "
               f"detail_vetoes={reg['detail_vetoes']} audio_anchors={reg['audio_anchors']}")
    assert summary + f" prior_vetoes={reg['prior_vetoes']} mode={reg['mode']}" in log, (log[-700:], summary)
    assert f"phase_vetoes={reg['phase_vetoes']}" in log
    assert f"support_vetoes={reg['support_vetoes']}" in log
    if 'initial_withheld' in reg:
        assert re.findall(r'initial_withheld=(\d+)', log) == [str(len(reg['initial_withheld']))]
    if assisted:
        overlap = re.search(r'lag_samples=(-?\d+) overlap_samples=(\d+)', log)
        if not overlap:
            assert 'Omitting PCM output' in log and 'av_delta_us=unknown' in log
            return
        for k, lane in enumerate('uv'):
            pcm = (out / lane).read_bytes()
            lag, length = map(int, overlap.groups())
            start = max(0, lag if k else -lag)
            source = invoke([host, '-v', 'error', '-i', paths[k], '-map', '0:a:0',
                             '-ar', '48000', '-ac', '1', '-f', 'f32le', '-']).stdout
            assert len(pcm) == length * 4 and pcm == source[start * 4:(start + length) * 4]
