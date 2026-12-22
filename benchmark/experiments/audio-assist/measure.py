#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare picture-only and sound-assisted regional matching on generated inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import numpy as np

from fixtures import BLOCK, COUNT, SOURCES, aac_copy, check_graph, decode, encode, invoke, pictures


HERE = Path(__file__).resolve().parent
AAC = 'matched A PCM, B AAC 96k'
CASES = [('beacon', 0, 'matched'), ('traffic', 0, 'matched')]
CASES.extend(('beacon', trim, kind) for trim in (12, 6)
             for kind in ('matched', 'silence', 'wrong_offset'))
CASES.append(('beacon', 6, AAC))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def known(trim):
    return {(i, j) for j, i in enumerate(range(trim, COUNT, 2))}


def mapped(case, mode):
    return set(map(tuple, case['arms'][mode]['pairs']))


def compare(args, root, paths, raw, gold, same_origin):
    arms = {}
    for mode in ['picture', 'audio'] + (['clock'] if same_origin else []):
        audio, clock = mode == 'audio', mode == 'clock'
        flag = '--regional-recovery' if mode == 'picture' else '--regional-' + mode
        anchors = []
        for order in (1, -1):
            files = paths[::order]
            result = invoke([args.cli, flag, '--file-recovery', '--trace-gaps', *files],
                            allowed=(0, 2))
            data = json.loads(result.stdout)
            check_graph(args.ff, files, raw[::order], data, audio, root, clock, args.host)
            entries = {tuple(row[:2][::order]): row[2] for row in data['pairs']}
            assert len(entries) == len(data['pairs'])
            anchors.append(data['regional']['audio_anchors'])
            if order == 1:
                details = {k: (len(v) if isinstance(v, list) else v)
                           for k, v in data['regional'].items()}
                forward = entries
            else:
                assert forward == entries, (mode, 'order mismatch', forward.keys() ^ entries.keys())
        arms[mode] = dict(correct=len(entries.keys() & gold), wrong=len(entries.keys() - gold),
                          checks=details, anchors=anchors, pairs=sorted(entries),
                          bad=sorted(entries.keys() - gold))

    video, audio = (set(arms[k]['pairs']) for k in ('picture', 'audio'))
    diff = sorted(set(arms['clock']['pairs']) ^ audio) if same_origin else None
    return dict(eligible=len(gold), gained=sorted((audio - video) & gold),
                lost=sorted((video - audio) & gold), new_wrong=sorted((audio - video) - gold),
                clock_diff=diff, arms=arms)


def measure(args, scene, trim, sound):
    video = pictures(scene)[:COUNT]
    rng = np.random.PCG64(481927 + SOURCES.index(scene))
    pcm = ((rng.random_raw((COUNT, BLOCK)) % 21001).astype('i4') - 10500).astype('<i2')
    bpcm = pcm[trim:]
    if sound == 'silence':
        bpcm = np.zeros_like(bpcm)
    elif sound == 'wrong_offset':
        bpcm = pcm[:len(bpcm)]
    ids = list(range(trim, COUNT, 2))
    assert len(set(map(bytes, video))) == COUNT
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        left = encode(args.host, root, 'a', video, pcm, 20, 30)
        right = encode(args.host, root, 'b', video[ids], bpcm, 33, 15)
        if sound == AAC:
            right = aac_copy(args.host, args.probe, right, root/'aac.mp4')
        paths = [left, right]
        raw = [decode(args.host, path) for path in paths]
        assert list(map(len, raw)) == [COUNT, len(ids)]
        result = compare(args, root, paths, raw, known(trim), trim == 0)
        result.update(scene=scene, trim_ticks=trim, sound=sound,
                      pictures_sha256=[sha(b''.join(t)) for t in raw])
        return result


def check(cases):
    assert [(c['scene'], c['trim_ticks'], c['sound']) for c in cases] == CASES
    controls = {}
    for case in cases:
        trim = case['trim_ticks']
        key = case['scene'], trim
        ref = controls.setdefault(key, case)
        gold = known(trim)
        assert case['eligible'] == len(gold)
        assert case['pictures_sha256'] == ref['pictures_sha256'], (key, 'different pictures')
        assert ('clock' in case['arms']) == (trim == 0)
        for mode, arm in case['arms'].items():
            pairs = mapped(case, mode)
            assert len(pairs) == len(arm['pairs']) == arm['correct'] == len(pairs & gold)
            assert arm['wrong'] == 0 and not arm['bad']
        video, audio = (mapped(case, k) for k in ('picture', 'audio'))
        assert mapped(ref, 'picture') == video
        assert video <= audio <= gold
        assert audio - video == set(map(tuple, case['gained']))
        assert not case['lost'] and not case['new_wrong']
        if not trim:
            assert mapped(case, 'clock') == audio and case['clock_diff'] == []
        if case['sound'] in ('silence', 'wrong_offset'):
            assert video == audio
        if case['sound'] == AAC:
            assert audio == mapped(ref, 'audio')


def executable(value):
    path = shutil.which(value)
    if not path:
        raise argparse.ArgumentTypeError(f'cannot execute {value}')
    return Path(path).resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cli', type=executable, help='FrameAlign CLI with regional recovery')
    parser.add_argument('ff', type=executable, help='patched FFmpeg with framealign and avalign')
    parser.add_argument('--host', type=executable, default='ffmpeg', help='general FFmpeg with libx264')
    parser.add_argument('--probe', type=executable, default='ffprobe', help='general ffprobe')
    parser.add_argument('--check', action='store_true',
                        help='require the published pair maps, counters and decoded input hashes')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    os.environ['FRAMEALIGN_FFMPEG'] = str(args.ff)
    docs = dict(executables_sha256={'framealign': sha(args.cli.read_bytes()),
                                    'ffmpeg': sha(args.ff.read_bytes())},
                x264_host=invoke([args.host, '-version']).stdout.decode().splitlines()[0],
                numpy=np.__version__,
                helpers_sha256={k: sha((HERE/k).read_bytes()) for k in ('fixtures.py', 'measure.py')})
    cases = []
    for spec in CASES:
        row = measure(args, *spec)
        cases.append(row)
        a, b = (row['arms'][k] for k in ('picture', 'audio'))
        print(*spec, f"{a['correct']} -> {b['correct']} / {row['eligible']}",
              f"lost {len(row['lost'])}, wrong {b['wrong']}", file=sys.stderr)
    print(json.dumps(dict(**docs, cases=cases[:-1], aac=cases[-1]), indent=2), flush=True)
    check(cases)
    if args.check:
        saved = json.loads((HERE/'stats.json').read_text())['cases']
        saved.append(json.loads((HERE/'aac.json').read_text()))
        check(saved)
        for spec, expected, actual in zip(CASES, saved, cases, strict=True):
            assert expected == json.loads(json.dumps(actual)), (spec, 'differs from published run')
        print('All nine maps, counters and decoded picture hashes reproduced.', file=sys.stderr)


if __name__ == '__main__':
    main()
