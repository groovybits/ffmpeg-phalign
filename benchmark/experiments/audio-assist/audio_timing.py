#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check signed sound offset and FFmpeg A/V reports on the 400 ms guard cases."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from audio_guards import TRIM, noise, variants
from fixtures import BLOCK, COUNT, aac_copy, encode, invoke, pictures
from measure import executable, sha


def check(args, case, first, second, sign):
    result = invoke([args.cli, '--audio-align', first, second], allowed=(0, 1))
    graph = ('[0:v][1:v][0:a][1:a]avalign=regional_recovery=1:file_recovery=1[r][c][u][v];'
             '[u]ashowinfo,anullsink;[v]ashowinfo,anullsink')
    log = invoke([args.ff, '-nostdin', '-nostats', '-v', 'info', '-xerror',
                  '-filter_complex_threads', '1', '-threads', '1', '-i', first,
                  '-threads', '1', '-i', second, '-filter_complex', graph, '-map', '[r]',
                  '-map', '[c]', '-f', 'null', '-']).stderr.decode(errors='replace')
    av = re.findall(r'\bav_delta_us=(unknown|-?\d+)\b', log)
    assert len(av) == 1, (case, sign, av)
    traces = re.findall(r'lag_samples=(-?\d+) overlap_samples=(\d+) start_us=(-?\d+),(-?\d+) '
                        r'audio_delay_us=(-?\d+) correlation=(-?[\d.]+)', log)
    if result.returncode:
        assert b'no reliable constant audio offset' in result.stderr.lower()
        assert case in ('silence', 'replacement', 'drift', 'audio_cut', 'aac')
        assert not traces and av == ['unknown'] and 'Parsed_ashowinfo' not in log
        assert 'Omitting PCM output' in log
        return None

    measured = json.loads(result.stdout)
    assert len(traces) == 1 and 'Parsed_ashowinfo' in log
    assert case in ('matched', 'different_video', 'one_tick_early', 'one_tick_late', 'aac')
    lag, overlap, a, b, delay, corr = traces[0]
    assert list(map(int, [lag, overlap, a, b, delay])) == [
        measured['lag_samples'], measured['overlap_samples'], *measured['start_us'],
        measured['audio_delay_us']]
    assert measured['sample_rate'] == 48000
    assert measured['correlation'] == float(corr)
    ticks = TRIM + {'one_tick_early': 1, 'one_tick_late': -1}.get(case, 0)
    expected = -ticks * BLOCK * sign
    assert int(lag) == expected and int(delay) == round(expected * 1e6 / 48000)
    if case != 'aac':
        assert float(corr) == 1
        assert int(overlap) == (COUNT - max(TRIM, ticks)) * BLOCK
    delta = None if case == 'different_video' else int(delay) + sign*400000
    assert av[0] == ('unknown' if delta is None else str(delta))
    return dict(lag_samples=int(lag), delay_us=int(delay), av_delta_us=delta,
                overlap_samples=int(overlap), correlation=float(corr))


def run(args, root):
    reference = pictures('beacon')[:COUNT]
    unrelated = pictures('traffic')[TRIM:COUNT:2]
    pcm = noise(481927)
    left = encode(args.host, root, 'reference', reference, pcm, 20, 30)
    data = {}
    for case, track in variants(pcm):
        frames = unrelated if case == 'different_video' else reference[TRIM::2]
        right = encode(args.host, root, case, frames, track, 33, 15)
        if case == 'aac':
            right = aac_copy(args.host, args.probe, right, root/'delivery.mp4')
        fwd = check(args, case, left, right, 1)
        rev = check(args, case, right, left, -1)
        assert (fwd is None) == (rev is None)
        data[case] = [fwd, rev]
        print(case, fwd, rev, file=sys.stderr)
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cli', type=executable)
    ap.add_argument('ff', type=executable)
    ap.add_argument('--host', type=executable, default='ffmpeg')
    ap.add_argument('--probe', type=executable, default='ffprobe')
    args = ap.parse_args()
    if not __debug__:
        ap.error('Enable assertions')
    os.environ['FRAMEALIGN_FFMPEG'] = str(args.ff)
    with tempfile.TemporaryDirectory() as tmp:
        result = run(args, Path(tmp))
    print(json.dumps(dict(framealign=sha(args.cli.read_bytes()), ffmpeg=sha(args.ff.read_bytes()),
                          order=['reference_first', 'delivery_first'], offsets=result), indent=2))


if __name__ == '__main__':
    main()
