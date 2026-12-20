"""Recheck one synthetic zoom with a clean encode and a weak-blend encode.

Place beside test_detail.py or put its directory on PYTHONPATH. Run with
python3 -B test_paired_zoom.py /path/to/framealign paired-zoom.json
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import test_detail as fixture


def encode(path, frames, crf=None):
    # Match the fixture's preset and timing with one encoder thread.
    codec = ['ffv1'] if crf is None else ['libx264', '-crf', str(crf), '-preset', 'veryfast']
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-filter_threads', '1',
                    '-f', 'rawvideo', '-s', f'{fixture.W}x{fixture.H}', '-pix_fmt', 'yuv420p',
                    '-r', '30', '-i', '-', '-c:v', *codec, '-threads', '1',
                    '-fps_mode', 'passthrough', path],
                   input=frames.tobytes(), check=True, timeout=60)


def matches(binary, ref, candidate, mode, count, ff):
    fwd = fixture.match(binary, fixture.OPTIONS[mode], ref, candidate)
    rev = fixture.match(binary, fixture.OPTIONS[mode], candidate, ref)
    for result in (fwd, rev):
        assert result['left_count'] == result['right_count'] == count
        assert len(result['pairs']) == result['matched_count']
        last = (-1, -1)
        for i, j, _ in result['pairs']:
            assert last[0] < i < count and last[1] < j < count
            last = (i, j)
    assert fwd['pairs'] == [[j, i, d] for i, j, d in rev['pairs']]
    assert sorted(fwd['possible_mixtures']) == sorted(
        [j, i, d, r] for i, j, d, r in rev['possible_mixtures'])
    if ff is not None:
        fixture.check_filter(ff, mode, ref, candidate, fwd)
        fixture.check_filter(ff, mode, candidate, ref, rev)
    return fwd


def score(report, labels, zone):
    # Partition by candidate position. Only an exact unique ID is eligible.
    mapping = {j: i for i, j, _ in report['pairs']}
    eligible = {j for j in zone if labels[j] is not None}
    accepted = set(mapping).intersection(zone)
    correct = {j for j in accepted if labels[j] == mapping[j]}
    mixed = accepted - eligible
    other_wrong = (accepted & eligible) - correct
    reviewed = {j: reason for _, j, _, reason in report['possible_mixtures'] if j in zone}
    gaps = {j: reason for j, reason in report['right_gaps'] if j in zone}
    assert set(gaps) == set(zone) - accepted
    assert not (set(reviewed) & accepted)
    return dict(eligible=len(eligible), correct=len(correct), missed=len(eligible - correct),
                mixed_accepted=len(mixed), wrong_index=len(other_wrong),
                non_diagonal=[[mapping[j], j] for j in sorted(accepted) if mapping[j] != j],
                unpaired=sorted(set(zone) - accepted),
                gap_reasons=dict(Counter(gaps.values())),
                withheld_by_reason=dict(Counter(reviewed.values())))


def run(binary, temp, ff, context=False):
    src = fixture.challenge('zoom')
    n = len(src)
    lookup = {frame.tobytes(): i for i, frame in enumerate(src)}
    assert len(lookup) == n == 80
    _, left, mixed, target = next(case for case in fixture.cases(src, True)
                                  if case[0] == 'blend_23_15')
    assert np.array_equal(left, src)
    assert [lookup.get(frame.tobytes()) for frame in mixed] == target
    assert [j for j, label in enumerate(target) if label is None] == list(range(29, 52))
    zones = {'before': range(29), 'target': range(29, 52), 'after': range(52, n)}
    ref = temp/'ref.mkv'
    encode(ref, src)
    for crf in (27, 39):
        encoded = {'clean': temp/f'clean-{crf}.mkv', 'blend': temp/f'blend-{crf}.mkv'}
        encode(encoded['clean'], src, crf)
        encode(encoded['blend'], mixed, crf)
        modes = ['baseline', 'texture', 'combined']
        if context:
            modes.append('context')
        for mode in modes:
            row = dict(crf=crf, mode=mode)
            maps = {}
            for arm, path in encoded.items():
                labels = list(range(n)) if arm == 'clean' else target
                report = matches(binary, ref, path, mode, n, ff)
                row[arm] = {zone: score(report, labels, ids) for zone, ids in zones.items()}
                maps[arm] = {(i, j) for i, j, _ in report['pairs']}
            # Identity-consistent decisions on the same 23 candidate positions.
            overlap = Counter()
            for j in zones['target']:
                clean = (j, j) in maps['clean']
                blend = (j, j) in maps['blend']
                overlap['both' if clean and blend else 'clean_only' if clean
                        else 'blend_only' if blend else 'neither'] += 1
            row['target_same_index_accepted'] = {k: overlap[k] for k in
                                                  ('both', 'clean_only', 'blend_only', 'neither')}
            yield row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('binary', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--filter', type=Path, help='Compare each mode with the Rust-backed FFmpeg filter')
    p.add_argument('--context', action='store_true', help='Include the two-sided context check')
    args = p.parse_args()
    if args.context:
        fixture.OPTIONS['context'] = [*fixture.OPTIONS['combined'], '--context']
    ff = args.filter.resolve(strict=True) if args.filter else None
    if args.output.exists():
        p.error('Provide a new output path')
    binary = args.binary.resolve(strict=True)
    with TemporaryDirectory(dir=args.output.parent) as folder:
        rows = list(run(binary, Path(folder), ff, args.context))
    result = dict(scene='zoom', zero_based_inclusive=[29, 51], next_frame_percent=15,
                  fps=30, encoding='libx264 veryfast, 1 thread', reverse_verified=True,
                  filter_verified=ff is not None,
                  binary_sha256=sha256(binary.read_bytes()).hexdigest(),
                  fixture_sha256=sha256(Path(fixture.__file__).read_bytes()).hexdigest(),
                  ffmpeg=subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0],
                  profile=fixture.PROFILE, options=fixture.OPTIONS, rows=rows)
    with args.output.open('x') as out:
        json.dump(result, out, indent=2)
        out.write('\n')
    for row in rows:
        print(row['crf'], row['mode'], 'target clean correct', row['clean']['target']['correct'],
              'target blends accepted', row['blend']['target']['mixed_accepted'],
              row['target_same_index_accepted'])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
