"""Reproduce shot detection, metadata and the risk of assuming equal frame offsets."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from scene_inputs import cases, W, H

FLAGS = ['--phash', 'mean64', '--temporal', '--sadd', '--check-mixes',
         '--recover-overlays', '--relock', '--texture', '--blend-guard', '--context']


def run(args, data=None, allowed=(0,)):
    p = subprocess.run(args, input=data, capture_output=True, timeout=60)
    if p.returncode not in allowed:
        raise RuntimeError(p.stderr.decode(errors='replace')[-400:])
    return p


def encode(path, frames, crf):
    run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-f', 'rawvideo', '-s', f'{W}x{H}',
         '-r', '30', '-pix_fmt', 'yuv420p', '-i', '-', '-c:v', 'libx264',
         '-crf', str(crf), '-threads', '1', '-g', '30', path], frames.tobytes())


def cli(binary, paths, scenes=True):
    flags = FLAGS if len(paths) == 2 else ['--phash', 'mean64']
    return json.loads(run([binary, *flags, *(['--scenes'] if scenes else []), *paths],
                          allowed=(0, 2) if len(paths) == 2 else (0,)).stdout)


def check_filter(binary, paths, report):
    graph = ('[0:v][1:v]framealign=scenes=1:relock=1:texture=1:blend_guard=1:context=1[r][c];'
             '[r]metadata=mode=print[meta]')
    log = run([binary, '-v', 'info', '-nostdin', '-xerror', '-nostats', '-threads', '1',
               '-i', paths[0], '-threads', '1', '-i', paths[1], '-filter_complex', graph,
               '-map', '[meta]', '-map', '[c]', '-f', 'null', '-']).stderr.decode()
    marks = re.findall(r'scene side=(\d+) id=(\d+) start=(\d+) end=(\d+) '
                       r'repeat_of=(-?\d+) peer=(-?\d+) recurring=(\d+)', log)
    triples = re.findall(r'pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+)', log)
    assert [list(map(int, tr)) for tr in triples] == report['pairs']
    expected = []
    for k, side, field in [(0, 'left', 'reference'), (1, 'right', 'candidate')]:
        frames = []
        for i, shot in enumerate(report['scenes'][side]['shots']):
            row = [k, i, shot['start'], shot['end'],
                   *[-1 if shot[key] is None else shot[key] for key in ('repeat_of', 'peer')],
                   int(shot['recurring'])]
            expected.append(row)
            frames.extend([row] * (shot['end'] - shot['start']))
        for tag, col in [('scene', 1), ('scene_start', 2), ('repeat_of', 4),
                         ('peer_scene', 5), ('recurring', 6)]:
            vals = re.findall(rf'lavfi\.phalign\.{field}_{tag}=(-?\d+)', log)
            assert list(map(int, vals)) == [frames[t[k]][col] for t in report['pairs']]
    assert [list(map(int, m)) for m in marks] == expected


def score_shots(c, view):
    result = Counter()
    for side, other in [('left', 'right'), ('right', 'left')]:
        data = view[side]
        shots = data['shots']
        boundaries = [0] + c[side + '_cuts'] + [len(c[side])]
        expected = set(boundaries[1:-1])
        actual = {s['start'] for s in shots[1:]}
        result.update(cuts=len(expected), detected=len(actual & expected),
                      extra_cuts=len(actual - expected))
        assert [(s['start'], s['end']) for s in shots] == list(zip(boundaries, boundaries[1:]))
        labels = c[side + '_labels']
        opposite = c[other + '_labels']
        for i, (label, shot) in enumerate(zip(labels, shots, strict=True)):
            assert len(shot['phash']) == 5
            assert abs(shot['start_us'] - shot['start'] * 1e6 / 30) < 501
            previous = [j for j in range(i) if labels[j] == label]
            assert shot['repeat_of'] == (previous[-1] if previous else None)
            assert shot['recurring'] == (labels.count(label) > 1)
            result.update(repeats=int(bool(previous)))
            unique = labels.count(label) == opposite.count(label) == 1
            assert shot['peer'] == (opposite.index(label) if unique else None)
            if side == 'left':
                result.update(links=int(unique))
        blocks = [[1, 4, 2]] if side == 'left' and c['name'] == 'repeated_break' else []
        assert data['repeated_blocks'] == blocks
        result.update(repeated_blocks=len(blocks))
        extras = {('insertion', 'right'): [[36, 54]], ('short_cut', 'right'): [[36, 39]],
                  ('similar_shots', 'left'): [[36, 64]], ('repeated_break', 'left'): [[106, 146]]}
        assert data['extra_ranges'] == extras.get((c['name'], side), [])
        result.update(bracketed_ranges=len(data['extra_ranges']))
    return result


def score_frames(c, report):
    # For the flash case both sides use the same authored flash.
    a, b = c['left_ids'], c['right_ids']
    ca, cb = Counter(a), Counter(b)
    gt = {(a.index(v), j) for j, v in enumerate(b) if ca[v] == cb[v] == 1}
    pairs = {(i, j) for i, j, _ in report['pairs']}
    view = report['scenes']
    left, right = [view[side]['shots'] for side in ('left', 'right')]
    def recurring(shots):
        return {i for s in shots if s['recurring'] for i in range(s['start'], s['end'])}

    x, y = recurring(left), recurring(right)
    warned = {(i, j) for i, j in pairs if i in x or j in y}
    copies = {(i, j) for i, j in pairs - gt if a[i] == b[j]}
    # Exploratory use only. A matching shot cannot prove the identity of all its frames.
    proposed = set()
    for s in left:
        if s['peer'] is None:
            continue
        t = right[s['peer']]
        if s['end'] - s['start'] == t['end'] - t['start']:
            proposed.update(zip(range(s['start'], s['end']), range(t['start'], t['end'])))
    extra = proposed - pairs
    return dict(eligible=len(gt), correct=len(pairs & gt), ambiguous=len(copies),
                wrong=len(pairs - gt - copies), flagged_copies=len(warned & copies),
                flagged_correct=len(warned & gt), extra_correct=len(extra & gt),
                extra_off_map=len(extra - gt))


def test_case(c, q, folder, args):
    paths = [folder / (key + '.mkv') for key in ('left', 'right')]
    for p, label, crf in zip(paths, ['left', 'right'], [22, q]):
        encode(p, c[label], crf)
    current = cli(args.cli, paths)
    plain = cli(args.cli, paths, False)
    assert plain == {k: v for k, v in current.items() if k != 'scenes'}
    reverse = cli(args.cli, paths[::-1])
    assert current['pairs'] == [[j, i, d] for i, j, d in reverse['pairs']]
    for side, alt in [('left', 'right'), ('right', 'left')]:
        assert current['scenes'][side] == reverse['scenes'][alt]
    solo = cli(args.cli, paths[:1])['scenes']['left']
    assert [dict(s, peer=None) for s in current['scenes']['left']['shots']] == solo['shots']
    check_filter(args.ff, paths, current)
    check_filter(args.ff, paths[::-1], reverse)
    if c["name"] == "alternating":
        assert not current["pairs"]
    return dict(case=c['name'], crf=q, **score_shots(c, current['scenes']),
                **score_frames(c, current))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cli', type=lambda p: Path(p).resolve())
    parser.add_argument('ff', type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    rows = []
    totals = Counter()
    for case in cases():
        for level in (24, 38):
            with TemporaryDirectory() as temp:
                row = test_case(case, level, Path(temp), args)
                rows.append(row)
                totals.update({k: v for k, v in row.items() if k not in ('case', 'crf')})
    print(json.dumps(dict(totals=totals, cases=rows), indent=2))


if __name__ == '__main__':
    main()
