# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare bridge.13 and bridge.14 against 72 generated deliveries, in both orders."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import delivery72_cases as fixtures
from compressed_hints import encode
from regional_verify import check_graph, comparison, invoke

# Only the explicit-relock bridge.13 map is hashed. The digest aggregates
# canonical per-order digests over the lexicographically sorted case keys.
BASELINE = '146a1684dd7e13892b69ca1583a32a60da6f29f2c3761f35e77c0c109ff338f8'
FIELDS = ('pairs', 'matched_steps', 'gap_hints', 'left_gaps', 'right_gaps',
          'left_timing', 'right_timing')
MODES = ('picture', 'audio', 'shared_clock')
SMOKE = {('scope', 'video_loop', 39), ('scope', 'half_rate', 27),
         ('platform', 'depth_10_to_8', 39)}


def deliver(root, frames, samples, rate, level, deep):
    from test_audioalign import run, wav
    audio = wav(root/'candidate.wav', samples.ravel())
    path = root/'candidate.mkv'
    run(['ffmpeg', '-v', 'error', '-n', '-f', 'rawvideo', '-s', '256x144',
         '-pix_fmt', 'yuv420p', '-r', str(rate), '-i', '-', '-i', audio,
         '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-threads', '1',
         '-preset', 'veryfast', '-crf', str(level), '-pix_fmt', 'yuv420p10le' if deep else 'yuv420p',
         '-g', '41', '-sc_threshold', '0', '-c:a', 'pcm_s16le', path], frames.tobytes())
    if deep:
        fmt = invoke(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                      'stream=pix_fmt', '-of', 'csv=p=0', path]).stdout.strip()
        assert fmt == b'yuv420p10le'
        normalized = root/'normalized.mkv'
        invoke(['ffmpeg', '-v', 'error', '-n', '-threads', '1', '-i', path, '-pix_fmt', 'yuv420p',
                '-c:v', 'ffv1', '-threads', '1', '-fps_mode', 'passthrough',
                '-c:a', 'copy', normalized])
        return normalized
    return path


def baseline(args, paths):
    from test_replays import FLAGS
    cmd = [args.baseline, *FLAGS, '--guard-replays', '--guard-chroma', '--scenes', '--trace-gaps', *paths]
    env = os.environ.copy()
    if args.baseline_ffmpeg:
        env['FRAMEALIGN_FFMPEG'] = str(args.baseline_ffmpeg)
    result = subprocess.run(cmd, capture_output=True, timeout=90, env=env)
    if result.returncode not in (0, 2):
        raise RuntimeError(result.stderr.decode(errors='replace')[-2000:])
    report = json.loads(result.stdout)
    digest = sha256(json.dumps({k: report[k] for k in FIELDS}, sort_keys=True).encode()).digest()
    return report, digest


def coordinates(report, expected_pts):
    assert [report[side+'_timing']['pts_us'] for side in ('left', 'right')] == expected_pts
    rows = [(i, j) for i, j, distance in report['pairs']]
    assert all(0 <= i < len(expected_pts[0]) and 0 <= j < len(expected_pts[1]) for i, j in rows)
    assert all(i < u and j < v for (i, j), (u, v) in zip(rows, rows[1:]))
    return set(rows)


def measure(args, files, raw, expected_pts, root):
    # No case label or truth map enters candidate selection.
    scores, digests = {}, []
    for direction in (1, -1):
        paths = files[::direction]
        pts = expected_pts[::direction]
        original, digest = baseline(args, paths)
        digests.append(digest)
        fixed = coordinates(original, pts)
        maps = {'released': fixed}
        for mode in MODES:
            audio, clock = mode == 'audio', mode == 'shared_clock'
            report = comparison(args.cli, paths, audio, clock)
            assert report['regional']['mode'] == mode
            pairs = coordinates(report, pts)
            if args.previous_regional:
                prior = comparison(args.previous_regional, paths, audio, clock)
                assert set(map(tuple, prior['pairs'])) <= set(map(tuple, report['pairs']))
            # Test complete baseline triples, including distance, and audit
            # reported additions. No substitution can pass on totals alone.
            assert set(map(tuple, original['pairs'])) <= set(map(tuple, report['pairs']))
            added = report['regional']['added']
            assert fixed <= pairs and pairs-fixed == set(map(tuple, added))
            assert len(added) == len(pairs-fixed)
            if args.graphs:
                with TemporaryDirectory(dir=root) as work:
                    check_graph(args.graphs, paths, raw[::direction], report, audio, Path(work), clock=clock)
            maps[mode] = pairs
        if direction == 1:
            scores = maps
        else:
            for mode, pairs in maps.items():
                assert scores[mode] == {(j, i) for i, j in pairs}, mode
    return scores, b''.join(digests)


def score(pairs, spec):
    modified, gold = set(spec['changed']), set(spec['gold'])
    out = Counter(correct=0, wrong_time=0, ambiguous=0, altered=0, shifted_altered=0)
    for i, j in pairs:
        wrong = i != spec['ids'][j]
        if j in modified:
            out['altered'] += 1
            out['shifted_altered'] += int(wrong)
        elif wrong:
            out['wrong_time'] += 1
        elif (i, j) in gold:
            out['correct'] += 1
        else:
            out['ambiguous'] += 1
    out.update(eligible=len(gold), missed=len(gold-pairs))
    return out


def trial(args, spec, video, sound, crf):
    from test_replays import decode
    with TemporaryDirectory() as temp:
        root = Path(temp)
        paths = [encode(root, 'ref', video[0], sound[0], 19),
                 deliver(root, video[1], sound[1], spec['fps'][1], crf, spec['case']=='depth_10_to_8')]
        raw = [decode(path) for path in paths]
        assert list(map(len, raw)) == list(map(len, video))
        for path, samples in zip(paths, sound, strict=True):
            pcm = invoke(['ffmpeg', '-v', 'error', '-nostdin', '-i', path,
                          '-map', '0:a:0', '-f', 's16le', '-']).stdout
            assert pcm == samples.tobytes()
        times = [[round(i*1000/rate)*1000 for i in range(len(frames))]
                 for frames, rate in zip(raw, spec['fps'], strict=True)]
        maps, digest = measure(args, paths, raw, times, root)
    gold = set(spec['gold'])
    for mode in MODES:
        extras = maps[mode]-maps['released']-gold
        assert not extras, (spec['scene'], spec['case'], crf, mode, 'ineligible additions', sorted(extras))
    return dict(scores={mode: score(rows, spec) for mode, rows in maps.items()},
                audio_clock_difference=len(maps['audio'] ^ maps['shared_clock']),
                audio_over_picture=len(maps['audio']-maps['picture']),
                lost_to_audio=len(maps['picture']-maps['audio'])), digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    def existing(path):
        return Path(path).resolve(strict=True)
    for field in ('bridge', 'baseline', 'cli'):
        parser.add_argument(field, type=existing)
    parser.add_argument('--baseline-ffmpeg', type=existing, help='Decoder used by the .13 CLI')
    parser.add_argument('--graphs', type=existing, help='Also check all three .14 FFmpeg graphs')
    parser.add_argument('--smoke', action='store_true', help='Three cases only')
    parser.add_argument('--strict-baseline', action='store_true', help='Require original codec-dependent map digest')
    parser.add_argument('--previous-regional', type=lambda p: Path(p).resolve(strict=True),
                        help='Also require all positions and distances from this earlier regional CLI')
    args = parser.parse_args()
    if not __debug__ or args.smoke and args.strict_baseline:
        parser.error('Use assertions and reserve --strict-baseline for the complete matrix')
    sys.path.insert(0, str(args.bridge))
    lock = fixtures.verify()
    for binary, number in [(args.baseline, 13), (args.cli, 14)]:
        ver = invoke([binary, '--version']).stdout.decode().strip()
        if not ver.endswith('bridge.'+str(number)):
            parser.error(f'Expected bridge.{number}, got {ver}')
    totals = {mode: Counter() for mode in ('released', *MODES)}
    digests, effects = {}, Counter()
    for spec, video, sound in fixtures.cases():
        for level in fixtures.LEVELS:
            key = spec['scene'], spec['case'], level
            if args.smoke and key not in SMOKE:
                continue
            assert key not in digests
            row, digests[key] = trial(args, spec, video, sound, level)
            for arm, counts in row['scores'].items():
                totals[arm].update(counts)
            effects.update({k: v for k, v in row.items() if k != 'scores'})
            print(json.dumps(dict(case=key, **row), sort_keys=True), flush=True)
    assert len(digests) == (len(SMOKE) if args.smoke else 72)
    digest = sha256(b''.join(digests[key] for key in sorted(digests))).hexdigest()
    matches = None if args.smoke else digest == BASELINE
    print(json.dumps(dict(comparisons=len(digests), scores=totals, effects=effects,
                          graphs=bool(args.graphs), fixture_sha256=lock,
                          baseline_sha256=digest, baseline_matches=matches), sort_keys=True))
    if args.strict_baseline and not matches:
        raise SystemExit('Historical baseline map digest differs. Check codecs and source revisions.')


if __name__ == '__main__':
    main()
