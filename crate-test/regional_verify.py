# SPDX-License-Identifier: LGPL-2.1-or-later
"""End-to-end regional recovery check. Uses generated video only."""
from collections import Counter
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import activity_cases
import beta_cases
import rc_repeat_cases
from beta_eval import encode, score


def invoke(command, allowed=(0,)):
    result = subprocess.run(command, capture_output=True, timeout=90)
    if result.returncode not in allowed:
        raise RuntimeError(' '.join(map(str, command)) + '\n' + result.stderr.decode(errors='replace')[-4000:])
    return result


def comparison(cli, paths, assisted, clock=False, file_mode=False):
    flag = '--regional-audio' if assisted else '--regional-recovery'
    if clock:
        flag = '--regional-clock'
    extra = ['--file-recovery'] if file_mode else []
    return json.loads(invoke([cli, flag, *extra, '--trace-gaps', *paths], (0, 2)).stdout)


def check_graph(ff, paths, raw, report, assisted, out, file_mode=False, clock=False):
    inputs = '[0:v][1:v]'
    node = 'framealign'
    suffix = '[r][c]'
    if assisted:
        inputs += '[0:a][1:a]'
        node = 'avalign'
        suffix += '[u][v]'
    settings = ':file_recovery=1' if file_mode else ''
    graph = f'{inputs}{node}=regional_recovery={2 if clock else 1}:trace_gaps=1{settings}{suffix}'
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
            source = invoke(['ffmpeg', '-v', 'error', '-i', paths[k], '-map', '0:a:0',
                             '-ar', '48000', '-ac', '1', '-f', 'f32le', '-']).stdout
            assert len(pcm) == length * 4 and pcm == source[start * 4:(start + length) * 4]


def evaluate(args, spec, paths, raw, out):
    from test_replays import FLAGS

    result = {}
    flags = [*FLAGS, '--guard-replays', '--guard-chroma']
    if args.file_recovery:
        flags[flags.index('--relock')] = '--file-recovery'
    for direction in (1, -1):
        files = paths[::direction]
        base = json.loads(invoke([args.baseline, *flags, *files], (0, 2)).stdout)
        locked = set(map(tuple, base['pairs']))
        fixed = {row[:2] for row in locked}
        for key in ('picture', 'assisted', 'clock'):
            audio = key == 'assisted'
            clock = key == 'clock'
            data = comparison(args.cli, files, audio, clock, args.file_recovery)
            entries = set(map(tuple, data['pairs']))
            if args.previous_regional:
                prior = comparison(args.previous_regional, files, audio, clock, args.file_recovery)
                earlier = set(map(tuple, prior['pairs']))
                assert earlier <= entries, (spec['case'], key, 'lost regional pairs', earlier-entries)
            assert locked <= entries, (spec['scene'], spec['case'], key, locked - entries)
            mapped = {row[:2] for row in entries}
            assert len(mapped) == len(data['pairs'])
            assert mapped - fixed == set(map(tuple, data['regional']['added']))
            check_graph(args.ff, files, raw[::direction], data, audio, out,
                        file_mode=args.file_recovery, clock=clock)
            if direction == 1:
                result[key] = mapped
                result['released'] = fixed
            else:
                assert result[key] == {(j, i) for i, j in mapped}
                assert result['released'] == {(j, i) for i, j in fixed}
    for key in ('picture', 'assisted', 'clock'):
        extra = (result[key] - result['released']) - beta_cases.eligible(spec)
        assert not extra, (spec['scene'], spec['case'], key, extra)
    scores = {k: score(spec, v) for k, v in result.items()}
    scores['assisted']['different_from_clock'] = len(result['assisted'] ^ result['clock'])
    return scores


def main():
    groups = {'frozen': beta_cases, 'fresh': activity_cases, 'holdout': rc_repeat_cases}
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('bridge', 'baseline', 'cli', 'ff'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--group', choices=(*groups, 'all'), default='all')
    parser.add_argument('--file-recovery', action='store_true')
    parser.add_argument('--previous-regional', type=lambda p: Path(p).resolve(strict=True),
                        help='Also require all positions and distances from this earlier regional CLI')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode

    beta_cases.verify()
    rc_repeat_cases.verify()
    lock = Path(activity_cases.__file__).with_suffix('.sha256')
    assert activity_cases.digest() == lock.read_text().strip()
    for name, gen in groups.items():
        if args.group not in ('all', name):
            continue
        totals = {key: Counter() for key in ['released', 'picture', 'assisted', 'clock']}
        for spec, video, audio in gen.cases():
            with TemporaryDirectory() as folder:
                root = Path(folder)
                rows = zip('ab', video, audio, spec['crf'], spec['fps'], strict=True)
                paths = [encode(root, *row) for row in rows]
                result = evaluate(args, spec, paths, [decode(p) for p in paths], root)
                for key, count in result.items():
                    totals[key].update(count)
                print(name, spec['scene'], spec['case'], result['assisted'], flush=True)
        print(json.dumps({name: totals}, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
