"""Compare the previous context CLI to the new CLI and Rust-backed FFmpeg."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import hidden_motion
import confirm_motion
import holdout_patches
import verify_patches
from test_motion_windows import check_filter, test_detail as fixture
from test_paired_zoom import encode

SPANS = ((11, 25, 1), (33, 34, -1), (46, 69, -1))


def cases(suite):
    generator = {'fresh': hidden_motion, 'confirm': confirm_motion,
                 'patches': holdout_patches, 'verify': verify_patches}.get(suite)
    names = generator.SCENES if generator else ('weave', 'shapes', 'zoom', 'spiral')
    for name in names:
        if generator:
            frames = generator.render(name)
        elif name in ('weave', 'shapes'):
            frames = fixture.render(name)
        else:
            frames = fixture.challenge(name)
        assert len({row.tobytes() for row in frames}) == len(frames) == 80
        yield name, frames


def edit(frames, weight):
    output = frames.copy()
    mixed = set()
    for lo, hi, step in SPANS:
        idx = np.arange(lo, hi)
        row = frames[idx].astype('int32') * (100-weight)
        row += frames[idx+step].astype('int32') * weight
        output[idx] = (row+50)//100
        if weight:
            mixed.update(range(lo, hi))
    assert mixed == {i for i, (a, b) in enumerate(zip(frames, output)) if not np.array_equal(a, b)}
    return output, mixed


def maps(cli, ff, left, right):
    def run(a, b):
        r = fixture.match(cli, fixture.OPTIONS['context'], a, b)
        assert r['settings']['context']
        if ff:
            check_filter(ff, a, b, r)
        return r

    fwd, rev = run(left, right), run(right, left)
    assert fwd['pairs'] == [[j, i, d] for i, j, d in rev['pairs']]
    assert fwd['possible_mixtures'] == [[j, i, d, tag] for i, j, d, tag in rev['possible_mixtures']]
    direct = {(i, j): d for i, j, d in fwd['pairs']}
    assert len(direct) == len(fwd['pairs'])
    assert [(i, j) for i, j in direct if i in fwd['context_recovered_left']] == [
        (i, j) for i, j in direct if j in rev['context_recovered_left']]
    flagged = {(i, j): d for i, j, d, tag in fwd['possible_mixtures'] if tag in ('neighbor_exposure', 'sparse_motion')}
    return direct, flagged


def compare(old, cli, ff, a, b, mixed, count):
    before, earlier = maps(old, None, a, b)
    after, withheld = maps(cli, ff, a, b)
    assert earlier.items() <= withheld.items() and not (after.keys() & withheld.keys())
    added = {pair: d for pair, d in withheld.items() if pair not in earlier}
    assert before == {**after, **added}, 'only the final screening step should change'
    truth = {(i, i) for i in range(count) if i not in mixed}
    previous, current = set(before), set(after)
    rejected = previous-current
    return dict(eligible=len(truth), altered=len(mixed),
                before_correct=len(previous & truth), before_wrong=len(previous-truth),
                correct=len(current & truth), wrong=len(current-truth),
                accepted_blends=sum(j in mixed for i, j in current),
                removed_wrong=len(rejected-truth), lost=len(rejected & truth),
                rejected=sorted(rejected), lost_pairs=sorted(rejected & truth))


def sweep(old, cli, ff, root, suite):
    for scene, frames in cases(suite):
        a = root/(scene+'.mkv')
        encode(a, frames)
        for weight in (0, 5, 10, 15, 25):
            other, mixed = edit(frames, weight)
            for crf in (20, 31, 39):
                b = root/f'{scene}-{weight}-{crf}.mkv'
                encode(b, other, crf)
                result = compare(old, cli, ff, a, b, mixed, len(frames))
                yield dict(scene=scene, weight=weight, crf=crf, **result)


def total(rows):
    return {key: sum(row[key] for row in rows) for key in (
        'eligible', 'altered', 'before_correct', 'before_wrong', 'correct', 'wrong',
        'accepted_blends', 'removed_wrong', 'lost')}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('old', 'cli', 'ffmpeg', 'output'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--suite', choices=('fixed', 'fresh', 'confirm', 'patches', 'verify'), default='fixed')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output filename')
    binaries = [p.resolve(strict=True) for p in (args.old, args.cli, args.ffmpeg)]
    assert binaries[0].read_bytes() != binaries[1].read_bytes()
    with TemporaryDirectory() as directory:
        rows = list(sweep(*binaries, Path(directory), args.suite))
    assert len(rows) == (60 if args.suite == 'fixed' else 30)
    totals = {w: total([r for r in rows if r['weight'] == w]) for w in (0, 5, 10, 15, 25)}
    print('clean', totals[0])
    print('edited', total([r for r in rows if r['weight']]))
    hashes = {name: sha256(p.read_bytes()).hexdigest()
              for name, p in zip(('previous', 'cli', 'filter'), binaries)}
    with args.output.open('x') as out:
        json.dump(dict(suite=args.suite, sha256=hashes, totals=totals, rows=rows), out, indent=2)
        out.write('\n')
