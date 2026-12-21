# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify regional recovery on a frozen synthetic cadence holdout.

Uses FFmpeg and ffprobe from PATH to generate and independently decode the
sources. Each matcher CLI uses its paired FFmpeg. Reports are aggregated by
comparison, once per ordered A/B pair after verifying the reverse order.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import cadence_cases as fixtures
from regional_verify import check_graph, comparison, invoke

MODES = ('picture', 'assisted', 'clock')


def pts_expr(values, start=0):
    """Encode an integer PTS table as a balanced lookup tree for setpts."""
    if len(values) == 1:
        return str(values[0])
    mid = len(values)//2
    left = pts_expr(values[:mid], start)
    right = pts_expr(values[mid:], start+mid)
    return f'if(lt(N,{start+mid}),{left},{right})'


def encode(folder, lane, video, samples, ms, crf):
    from test_audioalign import wav

    assert len(ms) == len(video)
    path = folder / (lane+'.mkv')
    sound = wav(folder / (lane+'.wav'), samples)
    graph = "settb=expr=1/1000,setpts='" + pts_expr(ms) + "'"
    cmd = ['ffmpeg', '-v', 'error', '-n', '-filter_threads', '1', '-f', 'rawvideo',
           '-s', f'{fixtures.W}x{fixtures.H}', '-pix_fmt', 'yuv420p', '-r', '30', '-i', '-',
           '-i', sound, '-map', '0:v', '-map', '1:a', '-vf', graph, '-enc_time_base:v', '1:1000',
           '-fps_mode:v', 'passthrough', '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast',
           '-crf', str(crf), '-g', '43', '-sc_threshold', '0', '-c:a', 'pcm_s16le', path]
    subprocess.run(cmd, input=video.tobytes(), check=True, timeout=60)
    probe = invoke(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                    '-show_entries', 'frame=pts:stream=time_base', '-of', 'json', path])
    data = json.loads(probe.stdout)
    assert data['streams'][0]['time_base'] == '1/1000'
    assert [row['pts'] for row in data['frames']] == ms
    pcm = invoke(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-map', '0:a:0', '-f', 's16le', '-'])
    assert pcm.stdout == samples.tobytes()
    return path


def pairs(report, pts):
    triples = set(map(tuple, report['pairs']))
    assert len(triples) == len(report['pairs']) == len({row[:2] for row in triples})
    for name, timestamps in zip(('left', 'right'), pts, strict=True):
        assert report[name+'_timing']['pts_us'] == [1000*t for t in timestamps]
    assert all(0 <= i < len(pts[0]) and 0 <= j < len(pts[1]) for i, j, _ in triples)
    return triples


def measure(builds, paths, raw, pts, out):
    from test_replays import FLAGS

    # Lock the pre-regional map independently of both optional recovery builds.
    reference, _ = builds['baseline']
    flags = [*FLAGS, '--guard-replays', '--guard-chroma']
    result = {}
    for direction in (1, -1):
        files = paths[::direction]
        timestamps = pts[::direction]
        os.environ['FRAMEALIGN_FFMPEG'] = str(builds['baseline'][1])
        base = json.loads(invoke([reference, *flags, *files], (0, 2)).stdout)
        locked = pairs(base, timestamps)
        fixed = {row[:2] for row in locked}
        maps = {'original': locked}
        for name, (cli, ff) in builds.items():
            os.environ['FRAMEALIGN_FFMPEG'] = str(ff)
            for mode in MODES:
                audio, clock = mode == 'assisted', mode == 'clock'
                report = comparison(cli, files, audio, clock)
                entries = pairs(report, timestamps)
                assert locked <= entries, 'original position or distance changed'
                extra = {row[:2] for row in entries} - fixed
                added = report['regional']['added']
                assert len(added) == len(extra) and set(map(tuple, added)) == extra
                check_graph(ff, files, raw[::direction], report, audio, out, clock=clock)
                maps[name, mode] = entries
        if 'candidate' in builds:
            for mode in MODES:
                assert maps['baseline', mode] <= maps['candidate', mode], 'prior pair or distance changed'
        if direction == 1:
            result = maps
        else:
            for key, rows in maps.items():
                assert result[key] == {(j, i, d) for i, j, d in rows}, 'reverse map differs'
    return {key: {r[:2] for r in rows} for key, rows in result.items()}


def classify(coords, spec):
    altered = set(spec['altered'])
    gold = set(spec['gold'])
    status = Counter(correct=0, modified=0, wrong_time=0, ambiguous=0)
    for i, j in coords:
        if j in altered:
            status['modified'] += 1
        elif spec['ids'][j] != i:
            status['wrong_time'] += 1
        elif (i, j) in gold:
            status['correct'] += 1
        else:
            status['ambiguous'] += 1
    assert sum(status.values()) == len(coords)
    status['accepted'] = len(coords)
    return status


def accumulate(totals, builds, spec, maps):
    gold = set(spec['gold'])
    original = maps['original']
    base = totals['original']
    base.update(classify(original, spec))
    base.update(eligible=len(gold), missed=len(gold-original))
    for name in builds:
        row = totals[name]
        row['audio_clock_difference'] += len(maps[name, 'assisted'] ^ maps[name, 'clock'])
        for mode in MODES:
            score = row[mode]
            selected = maps[name, mode]
            extra = selected-original
            score['added'].update(classify(extra, spec))
            score['total'].update(classify(selected, spec))
            score['total']['missed'] += len(gold-selected)
            if name == 'candidate':
                before = maps['baseline', mode]
                score['gained_vs_baseline'].update(classify(selected-before, spec))
                score['lost_vs_baseline'].update(classify(before-selected, spec))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('bridge', 'baseline_cli', 'baseline_ff', '--candidate-cli', '--candidate-ff'):
        parser.add_argument(field, type=lambda v: Path(v).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    if bool(args.candidate_cli) != bool(args.candidate_ff):
        parser.error('Supply both candidate binaries or neither')
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode

    builds = {'baseline': (args.baseline_cli, args.baseline_ff)}
    if args.candidate_cli:
        builds['candidate'] = (args.candidate_cli, args.candidate_ff)
    totals = {'fixture_sha256': fixtures.verify(), 'original': Counter()}
    for name, binaries in builds.items():
        fields = ['added', 'total']
        if name == 'candidate':
            fields.extend(('gained_vs_baseline', 'lost_vs_baseline'))
        row = {mode: {field: Counter() for field in fields} for mode in MODES}
        row['audio_clock_difference'] = 0
        for label, path in zip(('cli', 'ffmpeg'), binaries, strict=True):
            row[label+'_sha256'] = sha256(path.read_bytes()).hexdigest()
        totals[name] = row
    count = 0
    totals['cases'] = []
    for spec, video, pcm in fixtures.cases():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = zip('ab', video, pcm, spec['pts_ms'], spec['crf'], strict=True)
            paths = [encode(root, *row) for row in rows]
            raw = [decode(p) for p in paths]
            assert list(map(len, raw)) == list(map(len, video))
            maps = measure(builds, paths, raw, spec['pts_ms'], root)
            accumulate(totals, builds, spec, maps)
            last = 'candidate' if 'candidate' in builds else 'baseline'
            totals['cases'].append(dict(
                scene=spec['scene'], case=spec['case'], eligible=len(spec['gold']),
                original=classify(maps['original'], spec),
                recovered={key: classify(maps[last, key]-maps['original'], spec) for key in MODES}))
        count += 1
        if count % 4 == 0:
            print('Verified', count, 'comparisons', file=sys.stderr, flush=True)
    assert count == 16
    totals.update(comparisons=count, graph_checks=2*count*len(builds)*len(MODES))
    target = totals['candidate'] if 'candidate' in builds else totals['baseline']
    totals['clean_additions'] = all(target[k]['added']['correct'] == target[k]['added']['accepted']
                                    for k in MODES)
    if 'candidate' in builds:
        totals['retained_baseline_correct'] = all(target[k]['lost_vs_baseline']['correct'] == 0
                                                  for k in MODES)
    print(json.dumps(totals, sort_keys=True, indent=2))
    if not totals['clean_additions'] or not totals.get('retained_baseline_correct', True):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
