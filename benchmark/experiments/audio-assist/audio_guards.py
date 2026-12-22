#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Controlled A/V negative tests on a 400 ms trim. Separate from benchmark scoring."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np

from fixtures import BLOCK, COUNT, aac_copy, decode, encode, invoke, pictures
from measure import compare, executable, known, mapped, sha


TRIM = 12  # 400 ms at 30 fps
MODES = ('picture', 'audio')


def noise(seed):
    values = np.random.PCG64(seed).random_raw((COUNT, BLOCK))
    return ((values % 21001).astype('i4') - 10500).astype('<i2')


def variants(original):
    """Change only B's soundtrack, except for the explicit unrelated picture test."""
    matched = original[TRIM:]
    other = noise(981762)[TRIM:]
    yield 'matched', matched
    yield 'aac', matched
    yield 'silence', np.zeros_like(matched)
    yield 'replacement', other
    # Shift by one reference tick each way. No wraparound from the other end.
    yield 'one_tick_early', np.concatenate((matched[1:], other[-1:]))
    yield 'one_tick_late', original[TRIM-1:-1]
    # Delete 100 ms at 1.2 seconds, padding the tail with independent noise.
    yield 'audio_cut', np.concatenate((matched[:36], matched[39:], other[-3:]))
    # 500 ppm sample clock skew, about 1.3 ms over 2.6 seconds.
    samples = matched.ravel()
    clock = np.arange(samples.size)
    stretched = np.interp(clock / 1.0005, clock, samples)
    yield 'drift', np.rint(stretched).astype('<i2').reshape(matched.shape)
    yield 'different_video', matched


def run(args, root):
    ref = pictures('beacon')[:COUNT]
    foreign = pictures('traffic')[TRIM:COUNT:2]
    assert set(map(bytes, ref)).isdisjoint(map(bytes, foreign))
    pcm = noise(481927)
    left = encode(args.host, root, 'reference', ref, pcm, 20, 30)
    left_raw = decode(args.host, left)
    assert len(left_raw) == COUNT
    cases = {}
    for name, audio in variants(pcm):
        unrelated = name == 'different_video'
        frames = foreign if unrelated else ref[TRIM::2]
        assert audio.shape == pcm[TRIM:].shape
        right = encode(args.host, root, name, frames, audio, 33, 15)
        if name == 'aac':
            right = aac_copy(args.host, args.probe, right, root/'delivery.mp4')
        raw = [left_raw, decode(args.host, right)]
        assert len(raw[1]) == (COUNT-TRIM)//2
        gold = set() if unrelated else known(TRIM)
        case = compare(args, root, [left, right], raw, gold, False)
        case['pictures_sha256'] = [sha(b''.join(track)) for track in raw]
        cases[name] = case
        print(name, *(len(mapped(case, mode)) for mode in MODES),
              'of', case['eligible'], 'lost', len(case['lost']),
              'wrong', case['arms']['audio']['wrong'],
              'anchors', case['arms']['audio']['anchors'], file=sys.stderr)
    return cases


def validate(cases, before):
    assert set(cases) == {key for key, _ in variants(noise(481927))}
    if before is not None:
        assert cases.keys() == before.keys()
    control = cases['matched']
    for name, case in cases.items():
        negative = name == 'different_video'
        truth = set() if negative else known(TRIM)
        assert case['eligible'] == len(truth)
        assert case['pictures_sha256'][0] == control['pictures_sha256'][0]
        assert (case['pictures_sha256'] != control['pictures_sha256']) == negative
        for mode in MODES:
            actual = mapped(case, mode)
            assert actual <= truth, (name, mode, 'false matches', actual - truth)
            if before is not None:
                old = before[name]
                assert case['pictures_sha256'] == old['pictures_sha256'], (name, 'different inputs')
                lost = (mapped(old, mode) & truth) - actual
                assert not lost, (name, mode, 'lost correct pairs', lost)
        picture, assisted = (mapped(case, k) for k in MODES)
        assert picture <= assisted, (name, 'lost picture matches', picture - assisted)
        if not negative:
            assert picture == mapped(control, 'picture')
            # The Beta 3 native pair map contains three late locks.
            assert {(78, 33), (80, 34), (82, 35)} <= picture
        if name in ('silence', 'replacement'):
            assert assisted == picture, (name, 'unexpected sound effect')
        if name in ('matched', 'different_video'):
            assert min(case['arms']['audio']['anchors']) > 0, (name, 'sound not exercised')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cli', type=executable)
    ap.add_argument('ff', type=executable)
    ap.add_argument('--host', type=executable, default='ffmpeg')
    ap.add_argument('--probe', type=executable, default='ffprobe')
    ap.add_argument('--baseline', type=Path, help='Earlier JSON. Keep every correct pair per mode.')
    args = ap.parse_args()
    if not __debug__:
        ap.error('Enable assertions')
    os.environ['FRAMEALIGN_FFMPEG'] = str(args.ff)
    old = json.loads(args.baseline.read_text())['cases'] if args.baseline else None
    with tempfile.TemporaryDirectory() as tmp:
        result = run(args, Path(tmp))
    meta = {name: sha(binary.read_bytes()) for name, binary in
            [('framealign', args.cli), ('ffmpeg', args.ff)]}
    docs = dict(executables_sha256=meta, numpy=np.__version__,
                x264_host=invoke([args.host, '-version']).stdout.decode().splitlines()[0],
                cases=result)
    print(json.dumps(docs, indent=2), flush=True)
    validate(result, old)
    print('Passed both input orders, both native paths, pair maps and output samples.',
          file=sys.stderr)


if __name__ == '__main__':
    main()
