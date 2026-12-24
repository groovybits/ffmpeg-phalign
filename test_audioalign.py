# Copyright (c) 2026 Christi Kennedy
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generate two local streams, measure known edits and check the output samples."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import wave

import numpy as np

from suite_fixtures import FLAGS, moving, run

CHECKS = 'relock=1:texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1'


def wav(path, samples, rate=48000):
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, rate, 0, 'NONE', 'NONE'))
        f.writeframes(samples.astype('<i2').tobytes())
    return path


def movie(folder, name, video, samples, start=0):
    sound = wav(folder / (name+'.wav'), samples)
    path = folder / (name+'.mkv')
    run(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-s', '256x144', '-pix_fmt',
         'yuv420p', '-r', '30', '-i', '-', '-itsoffset', str(start), '-i', sound,
         '-map', '0:v', '-map', '1:a', '-c:v', 'ffv1', '-c:a', 'pcm_s16le', path],
        video.tobytes())
    return path


def graph(ff, files, combined=False):
    spec = ('[0:v][1:v][0:a][1:a]avalign='+CHECKS+'[v][w][a][b]' if combined
            else '[0:a][1:a]audioalign[a][b]')
    return [ff, '-nostdin', '-nostats', '-hide_banner', '-i', files[0], '-i', files[1],
            '-filter_complex', spec]


def fail(cmd, reason):
    p = subprocess.run(cmd, capture_output=True, timeout=30)
    assert p.returncode != 0 and reason in p.stderr.lower(), p.stderr[-400:]


def check_sound(path, cli, ff):
    rng = np.random.default_rng(30078)
    x = rng.integers(-12000, 12000, 60000)
    ref = wav(path/'signal.wav', x)
    # Exercise every coarse signature phase and a second, lossy encode.
    for i in range(32):
        lag = 2400+i
        y = np.r_[np.zeros(lag), x]
        cand = wav(path/'shift.wav', y)
        for coded in [False, True] if i in (0, 7, 15, 16, 18, 27) else [False]:
            if coded:
                encoded = path/'shift.m4a'
                run(['ffmpeg', '-v', 'error', '-y', '-i', cand, '-c:a', 'aac',
                     '-b:a', '128k', encoded])
                cand = encoded
            for sign, files in [(1, [ref, cand]), (-1, [cand, ref])]:
                m = json.loads(run([cli, '--audio-align', *files]).stdout)
                assert m['lag_samples'] == lag*sign
                p = run([*graph(ff, files), '-map', '[a]', '-map', '[b]', '-f', 'null', '-'])
                assert f'lag_samples={lag*sign} '.encode() in p.stderr
    print('32 PCM phases and 6 AAC offsets recovered in both orders by CLI and audioalign')

    for name, a, b in [
        ('mute', x, x*0),
        ('loop', np.tile(x[:600], 100), np.tile(x[:600], 100)),
        ('different', x, rng.integers(-12000, 12000, len(x))),
        ('jump', x, np.r_[x[:30000], x[30480:]]),
        ('short', x[:12000], x[:12000]),
    ]:
        files = [wav(path/'a.wav', a), wav(path/'b.wav', b)]
        fail([cli, '--audio-align', *files], b'no reliable')
        fail([*graph(ff, files), '-map', '[a]', '-map', '[b]', '-f', 'null', '-'], b'no reliable')
    print('Withheld silence, periodic loop, unrelated content, internal skip and short input')



def check_fingerprints(path, cli, ff):
    def query(*sources):
        return json.loads(run([cli, '--audio-fingerprints', *sources]).stdout)

    def logged(sources, success):
        cmd = graph(ff, sources)+['-loglevel', 'verbose', '-map', '[a]', '-map', '[b]', '-f', 'null', '-']
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        assert (result.returncode == 0) == success, result.stderr[-500:]
        if not success:
            assert b'No reliable constant audio offset' in result.stderr
        return [list(map(int, m)) for m in re.findall(
            rb'audio_anchor=\d+ reference_us=(-?\d+) candidate_us=(-?\d+) scored=0', result.stderr)]

    rng = np.random.default_rng(154)
    x = rng.integers(-13000, 13000, 144000)
    a = wav(path/'reference.wav', x)
    b = wav(path/'splice.wav', np.r_[x[:72000], x[81600:]])
    encoded = path/'splice.m4a'
    run(['ffmpeg', '-v', 'error', '-i', b, '-c:a', 'aac', '-b:a', '128k', encoded])
    assert len(query(a)['rows']) == 293
    for second in (b, encoded):
        forward = query(a, second)['anchors_us']
        reverse = query(second, a)['anchors_us']
        assert sorted(forward) == sorted([j, i] for i, j in reverse)
        assert forward == logged([a, second], False)
        assert reverse == logged([second, a], False)
        assert all((i < 1500000 and j == i) or (i >= 1700000 and j == i-200000)
                   for i, j in forward)
        before = sum(i == j for i, j in forward)
        assert before >= 100 and len(forward)-before >= 100
        print(second.suffix, before, 'anchors before deletion,', len(forward)-before, 'after')
    loop = wav(path/'loop.wav', np.tile(x[:4800], 20))
    other = wav(path/'noise.wav', rng.integers(-13000, 13000, 144000))
    for pair in [(a, other), (loop, loop)]:
        assert not query(*pair)['anchors_us'] and not logged(pair, False)

    # Resample a level and polarity change and preserve its signed difference.
    t = np.arange(3*44100)/44100
    amp = (.5-.5*np.cos(t*31))**.4
    z = (np.sin(2*np.pi*(236*t+59*t**2)) + .6*np.cos(2*np.pi*(320*t+12*np.sin(8*t)))
         + .04*rng.normal(size=len(t)))*amp*10000
    src = wav(path/'chirp.wav', z, 44100)
    dst = wav(path/'inverted.wav', np.r_[np.zeros(5292), -.5*z], 44100)
    for sign, pair in [(1, [src, dst]), (-1, [dst, src])]:
        m = json.loads(run([cli, '--audio-align', *pair]).stdout)
        assert m['lag_samples'] == sign*5760 and m['correlation'] < -.999
        assert abs(m['gain_db']+sign*6.02) < .01
        anchors = query(*pair)['anchors_us']
        assert anchors and anchors == logged(pair, True)
        assert all(j-i == 120000*sign for i, j in anchors)
    print('Verified resampling, signed gain, polarity and 120 ms delay')


def check_pair(path, cli, ff, vmaf):
    x = np.random.default_rng(3107).integers(-12000, 12000, 96000)
    a = moving(431, 60)
    lag = 1789
    ref = movie(path, 'ref', a, x)
    for name, indices, start in [('trim', list(range(3, 60)), 0),
                                 ('cut', [k for k in range(60) if k != 29], 0),
                                 ('late', list(range(60)), 0.08)]:
        cand = movie(path, name, a[indices], np.r_[np.zeros(lag), x], start)
        for sign, files in [(1, [ref, cand]), (-1, [cand, ref])]:
            report = json.loads(run([cli, '--av-align', *files]).stdout)
            base = json.loads(run([cli, *FLAGS, '--guard-replays', '--guard-chroma', *files]).stdout)
            m = report.pop('audio')
            assert base == report
            pairs = [[i, j, 0] if sign == 1 else [j, i, 0] for j, i in enumerate(indices)]
            assert report['pairs'] == pairs
            delay = (37271+round(start*1e6))*sign
            av = None if name == 'cut' else delay + (100000*sign if name == 'trim' else 0)
            assert (m['lag_samples'], m['overlap_samples'], m['correlation'], m['rms_difference'],
                    m['audio_delay_us'], m['av_delta_us']) == (lag*sign, len(x), 1., 0., delay, av), m
            for both in (False, True):
                cmd = graph(ff, files, both)
                outputs = []
                if both:
                    for key in 'vw':
                        dest = path/key
                        outputs += ['-map', '['+key+']', '-c:v', 'rawvideo', '-f', 'rawvideo', dest]
                for key in 'ab':
                    outputs += ['-map', '['+key+']', '-c:a', 'pcm_s16le', '-f', 's16le', path/key]
                p = run([*cmd, '-y', *outputs])
                log = p.stderr.decode()
                assert f'lag_samples={lag*sign} overlap_samples={len(x)} ' in log
                assert f'audio_delay_us={delay} ' in log
                for key in 'ab':
                    assert (path/key).read_bytes() == x.astype('<i2').tobytes()
                if both:
                    assert 'av_delta_us='+('unknown' if av is None else str(av)) in log
                    observed = re.findall(r'pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+) reference_pts=(\d+) candidate_pts=(\d+)', log)
                    assert [list(map(int, row)) for row in observed] == [
                        [i,j,d,round(i*1000/30),round(j*1000/30)] for i,j,d in pairs]
                    for key in 'vw':
                        assert (path/key).read_bytes() == a[indices].tobytes()
            if vmaf:
                cmd = graph(ff, files, True)
                cmd[-1] += ';[w][v]libvmaf=log_fmt=json:log_path=vmaf.json[q]'
                p = subprocess.run([*cmd, '-map', '[q]', '-map', '[a]', '-map', '[b]',
                                    '-f', 'null', '-'], cwd=path, capture_output=True,
                                   check=True, timeout=30)
                assert b'VMAF score' in p.stderr
                assert len(json.loads((path/'vmaf.json').read_text())['frames']) == len(indices)
        print(name, len(indices), 'pairs, sample and picture bytes verified both ways')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cli', type=Path)
    parser.add_argument('ff', type=Path)
    parser.add_argument('--vmaf', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    with TemporaryDirectory() as folder:
        check_fingerprints(Path(folder), args.cli.resolve(), args.ff.resolve())
        check_pair(Path(folder), args.cli.resolve(), args.ff.resolve(), args.vmaf)
        check_sound(Path(folder), args.cli.resolve(), args.ff.resolve())
