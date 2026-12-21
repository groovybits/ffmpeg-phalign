# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare within-stream activity warnings on locked proposals. Never rescore a pair."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import activity_cases
import beta_cases
from beta_eval import encode, measure, score
from dual_hints import reverse
from repeat_check import competitors


def masks(raw, args):
    from test_replays import run
    graph = ('split=2[a][b];[a]scale=32:32:flags=area,format=gray,pad=96:32:0:0[w];'
             '[b]scale=96:96:flags=area,format=gray[g];[w][g]vstack=inputs=2')
    packed = run(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-s', '256x144',
                  '-pix_fmt', 'yuv420p', '-i', '-', '-filter_threads', '1', '-vf', graph,
                  '-pix_fmt', 'gray', '-threads', '1', '-f', 'rawvideo', '-'], b''.join(raw))
    assert len(packed.stdout) == len(raw)*96*128
    whole, grid = set(), set()
    for line in run([args.probe], packed.stdout).stdout.splitlines():
        end, lag, mask = map(int, line.split())
        assert 4 <= lag <= 96 and lag+3 <= end < len(raw) and mask in (1, 2, 3)
        for bit, marked in [(1, whole), (2, grid)]:
            if bit & mask:
                marked.update(range(end-3, end+1))
                marked.update(range(end-lag-3, end-lag+1))
    prior = competitors(args.old, raw)['motion96']
    return dict(whole=whole, grid=grid, either=whole | grid, prior=prior,
                union=prior | whole | grid)


def trial(args, spec, video, audio):
    from test_parity import filters
    from test_replays import decode
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [encode(root, *item) for item in
                 zip('ab', video, audio, spec['crf'], spec['fps'], strict=True)]
        raw = [decode(path) for path in paths]
        assert list(map(len, video)) == list(map(len, raw))
        a, b = (masks(stream, args) for stream in raw)
        results = []
        for direction in (1, -1):
            arms, slots, _ = measure(args, paths[::direction], raw[::direction],
                                     spec['fps'][::direction], root/str(direction))
            native, _ = filters(args.ff, 'phalign=window=32:sadd=1', *paths[::direction])
            arms['native'] = {(i, j) for i, j, _ in native}
            if direction == -1:
                arms = {k: reverse(p) for k, p in arms.items()}
            results.append((arms, slots))
    (forward, slots), (back, backward) = results
    assert slots[:2] == backward[:2]
    for key in ('released', 'assisted', 'picture'):
        assert forward[key] == back[key], (spec['scene'], spec['case'], key)

    gold = beta_cases.eligible(spec)
    fixed = forward['released']
    row = dict(scene=spec['scene'], case=spec['case'], slots=slots, arms={},
               native_reverse=score(spec, back['native']),
               native_difference=len(forward['native'] ^ back['native']))
    for key, pairs in forward.items():
        main = score(spec, pairs)
        main['accepted'] = len(pairs)
        row['arms'][key] = main
    # Give the proposals no access to authored IDs. Use lineage only to audit flags.
    audit = row['audit'] = {}
    for mask in a:
        def review(pairs):
            flagged = {(i,j) for i,j in pairs if i in a[mask] or j in b[mask]}
            return {k: v for k, v in score(spec, flagged).items()
                    if k not in ('eligible','missed')}
        audit[mask] = dict(released=review(fixed))
        for key in ('assisted', 'picture'):
            proposals = forward[key] - fixed
            assert fixed <= forward[key]
            audit[mask][key] = review(proposals)
        audit[mask]['sound_only'] = len({(i,j) for i,j in (forward['assisted']-forward['picture']) & gold
                                         if i in a[mask] or j in b[mask]})
    row['sound_gain'] = len((forward['assisted']-forward['picture']) & gold)
    row['sound_loss'] = len((forward['picture']-forward['assisted']) & gold)
    return row


def summarize(rows):
    def totals(items):
        total = Counter()
        for item in items:
            total.update(item)
        return dict(total)
    return dict(count=len(rows),
                arms={k: totals(r['arms'][k] for r in rows) for k in rows[0]['arms']},
                native_reverse=totals(r['native_reverse'] for r in rows),
                gain=sum(r['sound_gain'] for r in rows),
                loss=sum(r['sound_loss'] for r in rows),
                flagged={k: {**{name: totals(r['audit'][k][name] for r in rows)
                                  for name in ('released','picture','assisted')},
                              'sound_only': sum(r['audit'][k]['sound_only'] for r in rows)}
                         for k in rows[0]['audit']})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('filter', 'cli', 'ff', 'probe', 'old'):
        parser.add_argument(name, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('--fresh', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.filter))
    beta_cases.verify()
    assert activity_cases.digest() == Path(activity_cases.__file__).with_suffix('.sha256').read_text().strip()
    tests = activity_cases.cases() if args.fresh else beta_cases.cases()
    rows = []
    for spec, video, audio in tests:
        rows.append(trial(args, spec, video, audio))
        print(spec['scene'],spec['case'], file=sys.stderr, flush=True)
    print(json.dumps(dict(summary=summarize(rows), cases=rows), indent=2))


if __name__ == '__main__':
    main()
