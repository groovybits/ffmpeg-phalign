"""Compare regional timing evidence against frame IDs, outside the scoring path."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from test_compound import native
from test_cut_boundary import encode
from test_replays import compare, decode, labels
from test_two_clocks import dial, source, variants

HERE = Path(__file__).resolve().parent


def ribbons():
    """Fresh control with two diagonal ribbons over a slower textured pan."""
    y, x = np.indices((144, 256))
    field = np.random.default_rng(591).integers(0, 114, size=(24, 32))
    out = []
    for t in range(128):
        k = t//2
        bg = field[(y+k)//6 % 24, (x+k*2)//8 % 32]
        panel = (x >= 125) & (y < 51)
        stripe = (3*x+5*y+7*t) % 157 < 65
        lum = np.where(panel, 50+150*stripe, 52+bg)
        cb = np.where(panel, 150-67*stripe, 94+bg//2)[::2, ::2]
        cr = np.where(panel, 91+85*stripe, 169-bg//2)[::2, ::2]
        out.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    result = np.asarray(out, dtype='u1')
    assert len(set(map(bytes, result))) == len(result)
    return result


def probe(binary, a, b, pairs):
    checked = [(i, j) for i, j in sorted(pairs)
               if 7 <= i < len(a)-7 and 7 <= j < len(b)-7]
    votes = {}
    if checked:
        blocks = b''.join(b''.join(a[i-7:i+8]+b[j-7:j+8]) for i, j in checked)
        data = subprocess.check_output([binary], input=blocks, timeout=30)
        for pair, line in zip(checked, data.splitlines(), strict=True):
            if line != b'-':
                tile, lag = line.split()
                votes[pair] = (int(tile), float(lag))
    consistent = set()
    for (i, j), (tile, lag) in votes.items():
        group = [votes.get((i+k, j+k)) for k in (-1, 0, 1)]
        if all(v and v[0] == tile and v[1]*lag > 0 for v in group):
            shifts = [abs(v[1]) for v in group]
            if max(shifts) <= 2*min(shifts):
                consistent.add((i, j))
    complete = {(i, j) for i, j in checked
                if all((i+k, j+k) in pairs for k in range(-8, 9))}
    return votes, consistent, complete


def analyze(binary, a, b, pairs):
    votes, stable, complete = probe(binary, a, b, pairs)
    rev, rev_stable, rev_complete = probe(binary, b, a, {(j, i) for i, j in pairs})
    assert votes == {(j, i): (tile, -lag) for (i, j), (tile, lag) in rev.items()}
    assert stable == {(j, i) for i, j in rev_stable}
    assert complete == {(j, i) for i, j in rev_complete}
    return dict(votes=[[i, j, tile, round(lag, 7)] for (i, j), (tile, lag) in votes.items()],
                stable=sorted(stable), complete=len(complete), strict=sorted(stable & complete))


def compare_files(args, ref, target, level):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root/'a.mkv', root/'b.mkv']
        parts = [encode(p, pic, q, Fraction(30000, 1001))[0]
                 for p, pic, q in zip(paths, (ref, target), (22, level))]
        raw = list(map(decode, paths))
        _, front = compare(args.cli, args.ff, root, paths, raw, False)
        _, back = compare(args.cli, args.ff, root, paths[::-1], raw[::-1], True)
        assert front == {(j, i, d) for i, j, d in back}
        pairs = {(i, j) for i, j, _ in front}
        baseline = native(args.ff, *paths)
        return sorted(map(list, pairs)), baseline, analyze(args.probe, *parts, pairs)


def summarize(rows):
    total = Counter()
    for r in rows:
        good, repeat = labels(r['left'], r['right'])
        total.update(comparisons=1, eligible=len(good), complete=r['complete'])
        maps = {k: {tuple(p[:2]) for p in r[k]}
                for k in ('native', 'shared', 'votes', 'stable', 'strict')}
        assert maps['strict'] <= maps['stable'] <= maps['votes'] <= maps['shared']
        for name, pairs in maps.items():
            total[name+'_good'] += len(pairs & good)
            total[name+'_repeat'] += len(pairs & repeat)
            total[name+'_off'] += len(pairs-good-repeat)
    return dict(sorted(total.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe', 'output'):
        parser.add_argument(key, type=lambda s: Path(s).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a new output file')
    previous = json.loads((HERE/'two-clocks.json').read_text())['rows']
    rows = []
    for name in ('strip', 'badge', 'quiet', 'dial', 'ribbons'):
        src = dial() if name == 'dial' else ribbons() if name == 'ribbons' else source(name)
        for case, target, ids in variants(src):
            for level in (28, 39):
                current, baseline, stats = compare_files(args, src[::2], target, level)
                row = dict(scene=name, case=case, crf=level, shared=current, native=baseline,
                           left=list(range(0, 128, 2)), right=ids)
                if name != 'ribbons':
                    old = previous[len(rows)]
                    assert all(row[k] == old[k] for k in ('scene', 'case', 'crf', 'left', 'right'))
                    row['same_maps'] = all(row[k] == old[k] for k in ('shared', 'native'))
                rows.append({**row, **stats})
    assert len(rows) == 70
    result = dict(prior=summarize(rows[:56]), fresh=summarize(rows[56:]), rows=rows)
    with args.output.open('x') as f:
        json.dump(result, f, separators=(',', ':'))
        f.write('\n')
    print(result['prior'], result['fresh'])


if __name__ == '__main__':
    main()
