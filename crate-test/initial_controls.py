# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check single-picture restorations and clean H.264 controls for the initial veto.

The forced scan includes every authored correspondence even if the matcher
abstains. Its synthetic truth never enters the CLI or the FFmpeg graph.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

import cadence_cases
import cadence_verify as cv
from initial_verify import read_map
from regional_verify import check_graph
from retained_verify import all_positions


def clean_versions(folder, spec, source, sound):
    """Keep the timing and codec settings used during development."""
    for crf in (23, 26, 28, 30, 32, 34, 36, 38, 40):
        yield cv.encode(folder, f'clean-{crf}', source, sound, spec['pts_ms'][1], crf)
    variants = [(43, ('veryfast', 'medium', 'ultrafast'), (22, 25, 27, 29, 31, 33, 35, 37, 39)),
                (60, ('faster', 'superfast', 'ultrafast', 'veryfast', 'medium'),
                 (19, 23, 26, 28, 30, 32, 34, 36, 38, 40, 42))]
    for gop, presets, levels in variants:
        for preset, crf in ((p, c) for p in presets for c in levels):
            path = folder / f'{gop}-{preset}-{crf}.mkv'
            cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'rawvideo',
                   '-s', '256x144', '-pix_fmt', 'yuv420p', '-r', '30', '-i', '-',
                   '-c:v', 'libx264', '-threads', '1', '-preset', preset, '-crf', str(crf),
                   '-g', str(gop), '-sc_threshold', '0', path]
            subprocess.run(cmd, input=source.tobytes(), check=True, timeout=60)
            yield path


def clean(args):
    from test_replays import decode

    counts = Counter()
    for spec, video, audio in cadence_cases.cases():
        if spec['case'] != 'local':
            continue
        assert spec['ids'] == list(range(len(video[0])))
        assert spec['pts_ms'][0] == spec['pts_ms'][1]
        controls = dict(spec, altered=[], gold=list(enumerate(spec['ids'])))
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ref = decode(cv.encode(folder, 'ref', video[0], audio[0],
                                   spec['pts_ms'][0], spec['crf'][0]))
            for path in clean_versions(folder, spec, video[0], audio[1]):
                raw = [ref, decode(path)]
                assert all(len(row) == len(spec['ids']) for row in raw)
                flags, scores = all_positions(args.driver, folder, raw, controls, set())
                assert scores['correct'] == len(flags)
                counts.update(cases=1, authored=len(spec['ids']), flagged=len(flags))
    assert counts['cases'] == 182 and counts['authored'] == 182 * cadence_cases.COUNT
    return counts


def restored_trial(args, folder, spec, video, audio, ref_path, ref, before, target):
    from test_replays import decode

    i, j = target
    assert spec['ids'][j] == i and spec['ids'].count(i) == 1
    right = video[1].copy()
    right[j] = video[0][i]
    assert np.flatnonzero(np.any(right != video[1], axis=1)).tolist() == [j]
    truth = dict(spec, altered=[p for p in spec['altered'] if p != j],
                 gold=spec['gold'] + [target])
    pts = spec['pts_ms']
    paths = [ref_path, cv.encode(folder, 'twin', right, audio[1], pts[1], spec['crf'][1])]
    raw = [ref, decode(paths[1])]
    assert len(raw[1]) == len(right)
    prior, extra, _ = read_map(args.base_cli, args.base_ff, paths, pts, True, False)
    candidate, kept, data = read_map(args.cli, args.ff, paths, pts, True, False)
    assert candidate <= prior, 'new pair or changed distance'
    assert kept == extra, 'regional additions changed'
    check_graph(args.ff, paths, raw, data, True, folder)
    old, new = ({r[:2] for r in rows} for rows in (prior, candidate))
    locked = old - extra
    removed = old - new
    withheld = data['regional']['initial_withheld']
    assert removed <= locked and len(withheld) == len(removed)
    assert set(map(tuple, withheld)) == removed
    flags, forced = all_positions(args.driver, folder, raw, truth, locked)
    assert removed <= flags
    gold = set(truth['gold'])
    return dict(cases=1, graphs=1, authored=len(spec['ids']), eligible=len(gold),
                decoded_target_changed=int(before[j] != raw[1][j]),
                target_prior=int(target in old), target_locked=int(target in locked),
                target_candidate=int(target in new), target_flagged=int(target in flags),
                prior_correct=len(old & gold), candidate_correct=len(new & gold),
                removed=len(removed), lost_correct=len(removed & gold),
                forced_correct_flags=forced['correct'], forced_modified_flags=forced['modified'])


def restores(args):
    from test_replays import decode

    counts = Counter()
    for spec, video, audio in cadence_cases.cases():
        if not spec['altered']:
            continue
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rows = zip('ab', video, audio, spec['pts_ms'], spec['crf'], strict=True)
            paths = [cv.encode(folder, *row) for row in rows]
            ref, before = map(decode, paths)
            assert [len(ref), len(before)] == list(map(len, video))
            triples, added, _ = read_map(args.base_cli, args.base_ff, paths,
                                         spec['pts_ms'], True, False)
            targets = sorted((i, j) for i, j, _ in triples if j in spec['altered']
                             and ((i, j) in added) == (args.group == 'recovery'))
            if args.group == 'recovery':
                from retained_verify import HERE
                record = json.loads((HERE/'retained-results.json').read_text())
                for scene, case, rows in record['comparisons']['cadence']['changes']:
                    if (spec['scene'], spec['case']) == (scene, case):
                        assert not set(targets).intersection(map(tuple, rows))
                        targets.extend(map(tuple, rows))
            for target in targets:
                with TemporaryDirectory(dir=tmp) as trial:
                    counts.update(restored_trial(args, Path(trial), spec, video, audio,
                                                 paths[0], ref, before, target))
                if counts['cases'] % 20 == 0:
                    print('restores', counts['cases'], file=sys.stderr, flush=True)
    assert counts['cases'] == (21 if args.group == 'recovery' else 201)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('core', 'bridge', 'base_cli', 'base_ff', 'cli', 'ff'):
        parser.add_argument(field, type=lambda path: Path(path).resolve(strict=True))
    parser.add_argument('--group', choices=('clean', 'restores', 'recovery'), required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    sys.path.insert(0, str(args.bridge))
    lock = cadence_cases.verify()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(Path(__file__).with_name('initial_all.rs'), root)
        shutil.copy(args.core/'regional/initial.rs', root)
        subprocess.run(['rustc', '--edition=2021', '-O', 'initial_all.rs'],
                       cwd=root, check=True, timeout=90)
        args.driver = root/'initial_all'
        counts = clean(args) if args.group == 'clean' else restores(args)
    print(json.dumps(dict(group=args.group, fixture=lock, totals=counts), indent=2, sort_keys=True))
    if counts['flagged'] or counts['lost_correct'] or counts['forced_correct_flags']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
