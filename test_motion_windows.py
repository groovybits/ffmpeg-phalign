"""Measure motion proposals separately from the existing Rust/FFmpeg output."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import quiet_scenes
import test_bracket
import test_context
import test_detail
import test_local_patch
from test_paired_zoom import encode
from motion_windows import additions
from check_anchors import bracketed


def gray(path):
    data = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-nostdin', '-threads', '1', '-filter_threads', '1',
        '-i', path, '-vf', 'scale=32:32:flags=area,format=gray', '-an', '-threads', '1',
        '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'], timeout=60)
    return np.frombuffer(data, np.uint8).reshape(-1, 32, 32)


def check_filter(ff, a, b, report):
    graph = '[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1[r][c]'
    log = subprocess.run([ff, '-v', 'info', '-nostats', '-xerror', '-nostdin',
                          '-threads', '1', '-i', a, '-threads', '1', '-i', b,
                          '-filter_complex', graph, '-map', '[r]', '-map', '[c]',
                          '-f', 'null', '-'], check=True, capture_output=True, timeout=60).stderr
    counts = re.findall(rb'framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)', log)
    assert len(counts) == 1
    assert list(map(int, counts[0])) == [report[k] for k in ('left_count', 'right_count', 'matched_count')]
    matches = re.findall(rb'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                         rb'reference_pts=(-?\d+) candidate_pts=(-?\d+) steps=(\d+),(\d+),(\d+)', log)
    assert len(matches) == len(report['pairs']) == report['matched_count']
    for n, values in enumerate(matches):
        pair, i, j, distance, lhs, rhs, *steps = map(int, values)
        assert n == pair and [i, j, distance] == report['pairs'][n]
        assert steps == report['matched_steps'][n]
        # The generated MKV files have a 1/1000 time base. The CLI reports us.
        assert lhs*1000 == report['left_timing']['pts_us'][i]
        assert rhs*1000 == report['right_timing']['pts_us'][j]


def existing_cases():
    for name, src in [('marker', test_bracket.signals()), ('ticks', test_context.render(True)),
                      ('waves', test_context.render(False)), ('orbit', test_local_patch.orbit())]:
        lookup = {frame.tobytes(): i for i, frame in enumerate(src)}
        assert len(lookup) == len(src)
        for case, left, right, ids in test_context.scenarios(src):
            assert [lookup.get(f.tobytes()) for f in right] == ids
            ref = {lookup[f.tobytes()]: i for i, f in enumerate(left)}
            counts = Counter(ids)
            truth = {(ref[key], j) for j, key in enumerate(ids) if key in ref and counts[key] == 1}
            yield name, case, left, right, truth, ids


def edit_cases():
    """Additional cut positions and lengths, specified after seeing marker/drops."""
    for name, src in [('marker', test_bracket.signals()), ('orbit', test_local_patch.orbit())]:
        for start in (16, 23, 54):
            for length in (1, 2, 4):
                ids = [i for i in range(4, len(src)) if i not in range(start, start+length)]
                truth = {(i, j) for j, i in enumerate(ids)}
                yield name, f'cut_{start}_{length}', src, src[ids], truth, ids


def measure(cli, ff, a, b, truth, ids):
    maps = []
    extra = []
    guarded = []
    x, y = gray(a), gray(b)
    for ref, target, r, c in [(a, b, x, y), (b, a, y, x)]:
        report = test_detail.match(cli, test_detail.OPTIONS['context'], ref, target)
        check_filter(ff, ref, target, report)
        assert (len(r), len(c)) == (report['left_count'], report['right_count'])
        base = {(i, j) for i, j, _ in report['pairs']}
        veto = {(i, j) for i, j, *_ in report['possible_mixtures']}
        added = additions(r, c, base, veto)
        assert not added & base
        ordered = sorted(base | added)
        assert all(i < u and j < v for (i, j), (u, v) in zip(ordered, ordered[1:]))
        maps.append(report['pairs'])
        extra.append(added)
        guarded.append(bracketed(base, added))
    assert maps[0] == [[j, i, d] for i, j, d in maps[1]]
    assert extra[0] == {(j, i) for i, j in extra[1]}
    previous = {(i, j) for i, j, _ in maps[0]}
    assert guarded[0] == {(j, i) for i, j in guarded[1]}
    assert guarded[0] <= extra[0]
    gain = extra[0] & truth
    mistakes = extra[0] - truth
    return dict(eligible=len(truth), previous_correct=len(previous & truth),
                previous_wrong=len(previous - truth), gained=len(gain),
                new_wrong=len(mistakes), new_blends=sum(ids[j] is None for i, j in mistakes),
                guarded_gain=len(guarded[0] & truth), guarded_wrong=len(guarded[0]-truth),
                additions=sorted(extra[0]), false_additions=sorted(mistakes),
                guarded_additions=sorted(guarded[0]))


SUITES = {'fixed': existing_cases, 'fresh': quiet_scenes.cases, 'edits': edit_cases}


def run(cli, ff, folder, suite):
    for scene, case, left, right, truth, labels in SUITES[suite]():
        a = folder/f'{scene}-{case}.mkv'
        encode(a, left)
        for crf in ((18, 27, 36) if scene == 'marker' else quiet_scenes.CRFS):
            b = folder/f'{scene}-{case}-{crf}.mkv'
            encode(b, right, crf)
            row = dict(scene=scene, case=case, crf=crf,
                       **measure(cli, ff, a, b, truth, labels))
            print(scene, case, crf, row['gained'], row['new_wrong'], flush=True)
            yield row


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ffmpeg', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--suite', choices=SUITES, default='fixed')
    args = p.parse_args()
    if args.out.exists():
        p.error('Choose a new output filename')
    cli, ff = args.cli.resolve(strict=True), args.ffmpeg.resolve(strict=True)
    with TemporaryDirectory() as folder:
        rows = list(run(cli, ff, Path(folder), args.suite))
    assert len(rows) == {'fixed': 96, 'fresh': 60, 'edits': 54}[args.suite]
    total = {k: sum(row[k] for row in rows) for k in (
        'eligible', 'previous_correct', 'previous_wrong', 'gained', 'new_wrong', 'new_blends',
        'guarded_gain', 'guarded_wrong')}
    print(total)
    files = ('motion_windows.py', 'quiet_scenes.py', 'check_anchors.py', 'test_motion_windows.py',
             'test_detail.py', 'test_bracket.py', 'test_context.py', 'test_local_patch.py', 'test_paired_zoom.py')
    hashes = {name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in files}
    result = dict(sources_sha256=hashes, filter_sha256=sha256(ff.read_bytes()).hexdigest(),
                  cli_sha256=sha256(cli.read_bytes()).hexdigest(),
                  ffmpeg=subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0],
                  suite=args.suite, numpy=np.__version__, baseline_filter_verified=True, reverse_verified=True,
                  totals=total, rows=rows)
    with args.out.open('x') as out:
        json.dump(result, out, indent=2)
        out.write('\n')
