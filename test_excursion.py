"""Measure short repeat/drop edits against unique source IDs in both orders."""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import holdout_patches
from test_motion_windows import check_filter, test_detail as fixture
from test_paired_zoom import encode


def edits(n, positions=False):
    if positions:
        trials = product((13, 27, 54, 65), (2, 4))
    else:
        yield 'clean', list(range(n))
        trials = product((40,), (1, 2, 3, 4, 6))
    for start, run in trials:
        # The added copy and the missing ID are at opposite ends.
        for direction in (-1, 1):
            ids = list(range(n))
            end = start+1+run
            ids[start:end] = [k+direction for k in range(start, end)]
            prefix = f'{start}_' if positions else ''
            yield prefix + ('hold_first' if direction < 0 else 'drop_first') + f'_{run}', ids


def compare(old, cli, ff, a, b, ids):
    counts = Counter(ids)
    truth = {(i, j) for j, i in enumerate(ids) if counts[i] == 1}
    assert len(truth) == (len(ids) if len(counts) == len(ids) else len(ids)-2)
    maps = []
    for left, right in ((a, b), (b, a)):
        prior = fixture.match(old, fixture.OPTIONS['context'], left, right)
        after = fixture.match(cli, fixture.OPTIONS['context'], left, right)
        check_filter(ff, left, right, after)
        assert prior['possible_mixtures'] == after['possible_mixtures']
        before = {(i, j): d for i, j, d in prior['pairs']}
        accepted = {(i, j): d for i, j, d in after['pairs']}
        assert accepted.items() <= before.items()
        assert len(accepted) == after['matched_count']
        for i, j in before.keys() - accepted.keys():
            assert [i, 'conflict'] in after['left_gaps'] and [j, 'conflict'] in after['right_gaps']
            for field in ('resolved_left', 'context_recovered_left', 'temporal_left',
                          'sadd_left', 'texture_recovered_left'):
                assert i not in after[field]
            assert i not in after['overlay']['recovered_left']
        maps.append((before, accepted))
    for forward, reverse in zip(*maps):
        assert forward == {(j, i): d for (i, j), d in reverse.items()}
    previous, current = [set(m) for m in maps[0]]
    removed = previous-current
    repeated = {(i, j) for i, j in previous if counts[ids[j]] > 1 and i == ids[j]}
    return dict(eligible=len(truth), prior_correct=len(previous & truth),
                prior_wrong=len(previous-truth-repeated), prior_repeat=len(repeated),
                correct=len(current & truth), wrong=len(current-truth-repeated),
                repeat=len(current & repeated), lost=len(removed & truth),
                withheld=sorted(removed), errors=sorted(current-truth-repeated),
                ambiguous=sorted(current & repeated), prior_ambiguous=sorted(repeated))


def sweep(generator, old, cli, ff, folder, positions):
    for scene in generator.SCENES:
        src = generator.render(scene)
        lookup = {row.tobytes(): i for i, row in enumerate(src)}
        assert len(lookup) == len(src) == 80
        a = folder/f'{scene}.mkv'
        encode(a, src)
        for case, ids in edits(len(src), positions):
            assert [lookup[row.tobytes()] for row in src[ids]] == ids
            for crf in (20, 31, 39):
                b = folder/f'{scene}-{case}-{crf}.mkv'
                encode(b, src[ids], crf)
                result = compare(old, cli, ff, a, b, ids)
                yield dict(scene=scene, case=case, crf=crf, **result)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('old', 'cli', 'ffmpeg', 'output'):
        p.add_argument(arg, type=Path)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--held', action='store_true')
    group.add_argument('--confirm', action='store_true')
    group.add_argument('--extra', action='store_true')
    p.add_argument('--positions', action='store_true')
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new filename')
    generator = holdout_patches
    if args.held:
        import held_edits
        generator = held_edits
    elif args.confirm:
        import confirm_edits
        generator = confirm_edits
    elif args.extra:
        import confirm_motion
        generator = confirm_motion
    tools = [path.resolve(strict=True) for path in (args.old, args.cli, args.ffmpeg)]
    with TemporaryDirectory() as folder:
        rows = list(sweep(generator, *tools, Path(folder), args.positions))
    assert len(rows) == (96 if args.positions else 66)
    with args.output.open('x') as out:
        json.dump(rows, out, indent=2)
        out.write('\n')
    for scene in generator.SCENES:
        print(scene, {k: sum(r[k] for r in rows if r['scene'] == scene)
                      for k, v in rows[0].items() if type(v) is int and k != 'crf'})
