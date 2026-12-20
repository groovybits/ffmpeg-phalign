"""Compare two context matchers on identical generated inputs in both orders.

Run python3 -B test_sequence.py OLD CLI FILTER output.json. Keep this script
and sequence_scenes.py beside the FFmpeg bridge tests or put the latter on
PYTHONPATH. FFmpeg with FFV1 and libx264, Python 3.10+ and NumPy are required.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import sequence_scenes as scenes

from test_motion_windows import check_filter, test_detail as matcher
from test_paired_zoom import encode

# Encoder settings are separate experiments. Equal CRFs are not equal quality.
CODECS = {
    'h264': ['libx264', '-preset', 'veryfast'],
    'hevc': ['libx265', '-preset', 'veryfast', '-x265-params',
             'pools=none:frame-threads=1:log-level=error'],
    'vp9': ['libvpx-vp9', '-deadline', 'good', '-cpu-used', '5', '-b:v', '0'],
    'av1': ['libsvtav1', '-preset', '10', '-svtav1-params', 'lp=1'],
}


def compress(path, frames, codec, crf):
    subprocess.run([
        'ffmpeg', '-v', 'error', '-nostdin', '-n', '-filter_threads', '1',
        '-f', 'rawvideo', '-s', f'{scenes.W}x{scenes.H}', '-pix_fmt', 'yuv420p',
        '-r', '30', '-i', '-', '-c:v', *CODECS[codec], '-crf', str(crf),
        '-threads', '1', '-fps_mode', 'passthrough', path,
    ], input=frames.tobytes(), check=True, timeout=90)


EXTRA = [*matcher.OPTIONS['combined'], '--context']


def matches(cli, ff, a, b, n, m):
    def run(x, y, nx, ny):
        r = matcher.match(cli, EXTRA, x, y)
        assert (r['left_count'], r['right_count']) == (nx, ny)
        assert r['settings']['context'] and r['matched_count'] == len(r['pairs'])
        last = (-1, -1)
        for i, j, distance in r['pairs']:
            assert last[0] < i < nx and last[1] < j < ny and 0 <= distance <= 64
            last = i, j
        if ff is not None:
            check_filter(ff, x, y, r)
        return r

    forward = run(a, b, n, m)
    reverse = run(b, a, m, n)
    assert forward['pairs'] == [[j, i, d] for i, j, d in reverse['pairs']]
    assert sorted(forward['possible_mixtures']) == sorted(
        [j, i, d, tag] for i, j, d, tag in reverse['possible_mixtures'])
    return {(i, j) for i, j, _ in forward['pairs']}


def score(before, current, left, right, case):
    truth, repeated = scenes.labels(left, right)
    good0, good = before & truth, current & truth
    wrong0, wrong = before - truth - repeated, current - truth - repeated
    copies0, copies = before & repeated, current & repeated
    assert len(good) + len(wrong) + len(copies) == len(current)
    assert len(good0) + len(wrong0) + len(copies0) == len(before)
    return dict(
        eligible=len(truth), before_correct=len(good0), before_wrong=len(wrong0),
        before_repeat=len(copies0), before_accepted=len(before), correct=len(good),
        missed=len(truth-good), wrong=len(wrong), repeat=len(copies), accepted=len(current),
        gained_correct=len(good-good0), lost_correct=len(good0-good),
        added_wrong=len(wrong-wrong0), removed_wrong=len(wrong0-wrong),
        added_repeat=len(copies-copies0), removed_repeat=len(copies0-copies),
        wrong_blends=sum(right[j] is None and case.startswith('blend_') for i, j in wrong),
        added_wrong_pairs=sorted(wrong-wrong0), lost_correct_pairs=sorted(good0-good),
        gained_correct_pairs=sorted(good-good0), removed_wrong_pairs=sorted(wrong0-wrong),
        wrong_pairs=sorted(wrong), repeated_pairs=sorted(copies),
        before_repeated_pairs=sorted(copies0), matched_pairs=sorted(current))


def comparisons(old, cli, ff, root, codec):
    for scene, case, src, dst, left, right in scenes.cases():
        assert (matcher.W, matcher.H) == (scenes.W, scenes.H)
        assert max(len(src), len(dst)) <= 2048
        assert (len(src)+len(dst))*scenes.W*scenes.H <= 268435456
        a = root / f'{scene}-{case}-ref.mkv'
        encode(a, src)
        for crf in scenes.CRFS:
            b = root / f'{scene}-{case}-{crf}.mkv'
            compress(b, dst, codec, crf)
            previous = matches(old, None, a, b, len(src), len(dst))
            after = matches(cli, ff, a, b, len(src), len(dst))
            yield dict(scene=scene, case=case, crf=crf, reference_ids=left,
                       candidate_ids=right, **score(previous, after, left, right, case))


def totals(rows):
    counts = Counter()
    for row in rows:
        counts.update({k: v for k, v in row.items() if k != 'crf' and type(v) is int})
    assert counts['correct'] == counts['before_correct'] + counts['gained_correct'] - counts['lost_correct']
    assert counts['wrong'] == counts['before_wrong'] + counts['added_wrong'] - counts['removed_wrong']
    assert counts['missed'] + counts['correct'] == counts['eligible']
    return dict(comparisons=len(rows), **counts)


def print_counts(label, s):
    print(f"{label} | correct {s['before_correct']} -> {s['correct']} of {s['eligible']} "
          f"(+{s['gained_correct']} -{s['lost_correct']}) | missed {s['missed']} | "
          f"wrong {s['before_wrong']}/{s['before_accepted']} -> {s['wrong']}/{s['accepted']} "
          f"(+{s['added_wrong']} -{s['removed_wrong']}) | "
          f"ambiguous copies {s['before_repeat']} -> {s['repeat']}", flush=True)


def main():
    if not __debug__:
        raise SystemExit('Enable assertions for verification')
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('old', 'cli', 'filter', 'output'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--codec', choices=list(CODECS), default='h264')
    parser.add_argument('--check', action='store_true',
                        help='fail after writing results for new mistakes or lost correct pairs')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output file')
    binaries = [path.resolve(strict=True) for path in (args.old, args.cli, args.filter)]
    sources = [Path(__file__), Path(scenes.__file__)]

    def hashes():
        return dict(zip(('old', 'cli', 'filter', 'harness', 'generator'),
                        (sha256(p.read_bytes()).hexdigest() for p in binaries + sources)))

    pins = hashes()
    rows = []
    with TemporaryDirectory() as tmp:
        for row in comparisons(*binaries, Path(tmp), args.codec):
            print_counts(f"{row['scene']}/{row['case']} CRF {row['crf']}", row)
            rows.append(row)
    assert len(rows) == len(scenes.SCENES)*12*len(scenes.CRFS)
    assert len({(r['scene'], r['case'], r['crf']) for r in rows}) == len(rows)
    assert pins == hashes()
    result = dict(
        sha256=pins, profile=matcher.PROFILE + EXTRA, reverse_verified=True,
        candidate_filter_verified=True, filter_profile='framealign=relock=1:texture=1:blend_guard=1:context=1',
        ffmpeg=subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0],
        encoding=dict(reference='ffv1', candidate=CODECS[args.codec], fps=30, threads=1),
        scoring='Forward pairs count once. Repeated correct IDs are ambiguous and separate from wrong. '
                'Null IDs indicate blends or unrelated filler. Counts refer to source lineage before encoding.',
        totals=totals(rows), rows=rows)
    for key in ('scene', 'case', 'crf'):
        result['by_'+key] = {v: totals([row for row in rows if row[key] == v])
                             for v in sorted({row[key] for row in rows})}
    print_counts('All comparisons', result['totals'])
    with args.output.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')

    if args.check and any(result['totals'][key] for key in
                          ('added_wrong', 'lost_correct', 'added_repeat')):
        raise SystemExit('Found new wrong pairs, ambiguous copies or lost matches')


if __name__ == '__main__':
    main()
