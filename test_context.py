"""Compare the same input files with and without the before/after option."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import test_detail as fixture
from test_paired_zoom import encode

fixture.OPTIONS['context'] = [*fixture.OPTIONS['combined'], '--context']


def render(quiet):
    """Two generated motion profiles, including motion confined to a small patch."""
    y, x = np.indices((fixture.H, fixture.W), dtype=float)
    frames = []
    for i in range(fixture.COUNT):
        col = (x - 4*i + 3*np.sin(y*0.08 + i*0.18))
        row = y + 7*np.cos(x*0.06 - i*0.12)
        base = 105 + 31*np.cos(x/13) + 22*np.sin(y/9) + 18*np.sin((x+y)/7)
        if quiet:
            # A small moving group of vertical ticks on a fixed background.
            tick = (0.5 + 0.5*np.cos((x-0.9*i)*0.76))**4
            region = np.exp(-((x-49-1.35*i)/25)**2 - ((y-68)/10)**2)
            luma = base + region*(92*tick-22)
        else:
            wave = np.sin(col/7) + np.sin(row/4) + np.sin((col+row)/10)
            luma = base + 34*np.tanh(2.1*wave)
        cb = 110 + 16*np.sin(x/23)
        cr = 142 + 11*np.cos(y/13)
        frames.append(np.concatenate([luma.ravel(), cb[::2, ::2].ravel(),
                                      cr[::2, ::2].ravel()]).round().clip(16, 235).astype('uint8'))
    return np.array(frames)


def scenarios(src):
    ids = np.arange(len(src))
    yield 'clean', src, src, list(ids)
    for direction, weight, start, length in ((-1, 15, 22, 27), (1, 20, 37, 17), (1, 35, 51, 1)):
        dst = src.copy()
        pos = np.arange(start, start+length)
        dst[pos] = (src[pos].astype('int32')*(100-weight)
                    + src[pos+direction].astype('int32')*weight + 50)//100
        yield f'blend_{weight}_{direction}', src, dst, [None if i in pos else i for i in ids]
    keep = np.delete(ids, [0, 1, 2, 3, 19, 20, 48])
    yield 'drops', src, src[keep], list(keep)
    repeated = np.insert(ids, 42, [41]*4)
    yield 'repeated', src, src[repeated], list(repeated)
    # An insertion and a deletion return to the same offset inside a short gap.
    compensated = np.insert(np.delete(ids, 43), 40, 39)
    yield 'offset_excursion', src, src[compensated], list(compensated)
    yield 'disjoint', src[::2], src[1::2], list(ids[1::2])


def judge(binary, ff, a, b, truth, labels):
    result = {}
    maps = []
    for mode in ('combined', 'context'):
        flags = fixture.OPTIONS[mode]
        left = fixture.match(binary, flags, a, b)
        right = fixture.match(binary, flags, b, a)
        assert left['pairs'] == [[j, i, d] for i, j, d in right['pairs']]
        assert sorted(left['possible_mixtures']) == sorted(
            [j, i, d, why] for i, j, d, why in right['possible_mixtures'])
        if mode == 'context':
            fixture.check_filter(ff, mode, a, b, left)
            fixture.check_filter(ff, mode, b, a, right)
            assert left['settings']['context']
            assert left['context_recovered_left'] == [
                i for i, j, _ in left['pairs'] if j in right['context_recovered_left']]
        pairs = {(i, j) for i, j, _ in left['pairs']}
        assert len(pairs) == len(left['pairs']) == left['matched_count']
        assert left['right_count'] == len(labels)
        wrong = pairs - truth
        result[mode] = dict(correct=len(pairs & truth), wrong=len(wrong),
                            accepted_blends=sum(labels[j] is None for _, j in wrong))
        maps.append(pairs)
    add = maps[1] - maps[0]
    remove = maps[0] - maps[1]
    result.update(gained=len(add & truth), lost=len(remove & truth),
                  new_wrong=len(add - truth), removed_wrong=len(remove - truth))
    return result


def run(cli, ff, root, extra):
    for scene in ('ticks', 'waves'):
        src = render(scene == 'ticks')
        for name, lhs, rhs, ids in scenarios(src):
            lookup = {frame.tobytes(): i for i, frame in enumerate(src)}
            assert len(lookup) == len(src)
            assert [lookup.get(x.tobytes()) for x in rhs] == ids
            ref = {lookup[x.tobytes()]: i for i, x in enumerate(lhs)}
            counts = Counter(ids)
            truth = {(ref[idx], j) for j, idx in enumerate(ids)
                     if idx in ref and counts[idx] == 1}
            a = root/f'{scene}-{name}.mkv'
            encode(a, lhs)
            for crf in (25, 36, 43):
                b = root/f'{scene}-{name}-{crf}.mkv'
                encode(b, rhs, crf)
                yield dict(scene=scene, case=name, crf=crf, eligible=len(truth),
                           **judge(cli, ff, a, b, truth, ids))
    if extra:
        # Existing development and challenge material, now regression tests.
        for scene in ('zoom', 'spiral', 'weave', 'shapes'):
            stress = scene in ('zoom', 'spiral')
            src = fixture.challenge(scene) if stress else fixture.render(scene)
            for name, lhs, rhs, labels in fixture.cases(src, stress):
                counts = Counter(labels)
                truth = {(int(idx), j) for j, idx in enumerate(labels)
                         if idx is not None and counts[idx] == 1}
                a = root/f'{scene}-{name}.mkv'
                hz = '15' if name == 'even_odd' else '30'
                fixture.encode(a, lhs, hz)
                for crf in (27, 39):
                    b = root/f'{scene}-{name}-{crf}.mkv'
                    fixture.encode(b, rhs, hz, crf)
                    yield dict(scene=scene, case=name, crf=crf, eligible=len(truth),
                               **judge(cli, ff, a, b, truth, labels))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ffmpeg', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--regression', action='store_true')
    args = p.parse_args()
    cli = args.cli.resolve(strict=True)
    ff = args.ffmpeg.resolve(strict=True)
    if args.out.exists():
        p.error('Choose a new report path')
    with TemporaryDirectory() as directory:
        rows = []
        for row in run(cli, ff, Path(directory), args.regression):
            rows.append(row)
            print(row['scene'], row['case'], row['crf'], row['context'], flush=True)
    report = dict(cli_sha256=hashlib.sha256(cli.read_bytes()).hexdigest(),
                  filter_verified=True, reverse_verified=True, rows=rows)
    with args.out.open('x') as out:
        json.dump(report, out, indent=2)
        out.write('\n')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
