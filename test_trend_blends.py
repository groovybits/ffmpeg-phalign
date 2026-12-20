"""Can a run of similar changes rule out weak blends made before encoding?"""
import argparse
from bisect import bisect_left
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from test_detail import challenge, render, match, OPTIONS
from test_motion_windows import gray, check_filter
from test_paired_zoom import encode
from test_trend import propose


def screen(cli, ff, a, b, hits):
    report = match(cli, OPTIONS['context'], a, b)
    check_filter(ff, a, b, report)
    base = {(i, j) for i, j, _ in report['pairs']}
    veto = {(i, j) for i, j, *_ in report['possible_mixtures']}
    left, right = sorted(i for i, j in base), sorted(j for i, j in base)
    taken_a = {i for i, j in base | veto}
    taken_b = {j for i, j in base | veto}
    free = {(i, j) for i, j in hits if i not in taken_a and j not in taken_b
            and bisect_left(left, i) == bisect_left(right, j)}
    added = {(i, j) for i, j in free if not any((i-u)*(j-v) < 0 for u, v in free)}
    assert not added & base
    return report['pairs'], added


def run(folder, cli, ff):
    for scene in ('weave', 'shapes', 'zoom', 'spiral'):
        src = render(scene) if scene in ('weave', 'shapes') else challenge(scene)
        assert len(src) == len(set(row.tobytes() for row in src)) == 80
        ref = folder/f'{scene}.mkv'
        encode(ref, src)
        a = gray(ref).reshape(len(src), -1)
        for weight in (0, 5, 10, 15, 25):
            other = src.copy()
            changed = set()
            for lo, hi, sign in [(11, 25, 1), (33, 34, -1), (46, 69, -1)]:
                rows = np.arange(lo, hi)
                mixture = src[rows].astype('int32')*(100-weight)
                mixture += src[rows+sign].astype('int32')*weight
                other[rows] = (mixture+50)//100
                if weight:
                    changed.update(map(int, rows))
            assert changed == {i for i in range(len(src)) if not np.array_equal(src[i], other[i])}
            truth = {(i, i) for i in range(len(src)) if i not in changed}
            for crf in (20, 31, 39):
                dst = folder/f'{scene}-{weight}-{crf}.mkv'
                encode(dst, other, crf)
                b = gray(dst).reshape(len(src), -1)
                hits = propose(a, b)
                assert hits == {(j, i) for i, j in propose(b, a)}
                pairs, added = screen(cli, ff, ref, dst, hits)
                reverse, back = screen(cli, ff, dst, ref, {(j, i) for i, j in hits})
                assert pairs == [[j, i, d] for i, j, d in reverse]
                assert added == {(j, i) for i, j in back}
                base = {(i, j) for i, j, _ in pairs}
                yield dict(previous_correct=len(base & truth), previous_wrong=len(base-truth),
                           previous_blends=sum(j in changed for i, j in base),
                           gained=len(added & truth), new_wrong=len(added-truth),
                           new_blends=sum(j in changed for i, j in added),
                           additions=sorted(added), false_additions=sorted(added-truth),
                           scene=scene, weight=weight, crf=crf, eligible=len(truth),
                           correct=len(hits & truth), wrong=len(hits-truth),
                           blends=sum(j in changed for i, j in hits),
                           proposals=sorted(hits), errors=sorted(hits-truth))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ffmpeg', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new filename')
    with TemporaryDirectory() as folder:
        rows = list(run(Path(folder), args.cli.resolve(strict=True), args.ffmpeg.resolve(strict=True)))
    assert len(rows) == 60
    totals = {weight: {key: sum(r[key] for r in rows if r['weight'] == weight)
                       for key in ('eligible', 'correct', 'wrong', 'blends', 'previous_correct',
                                   'previous_wrong', 'previous_blends', 'gained', 'new_wrong', 'new_blends')}
              for weight in sorted({r['weight'] for r in rows})}
    print(totals)
    with args.output.open('x') as f:
        json.dump(dict(rule_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                       cli_sha256=sha256(args.cli.read_bytes()).hexdigest(),
                       filter_sha256=sha256(args.ffmpeg.read_bytes()).hexdigest(),
                       totals=totals, rows=rows), f, indent=2)
        f.write('\n')
