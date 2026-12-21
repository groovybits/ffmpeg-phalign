# SPDX-License-Identifier: LGPL-2.1-or-later
"""Can a common local change distinguish two occurrences flagged as repeats?"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from repeat_check import historical, inspect, encode, self_test
import repeat_detail_inputs
import repeat_holdout
import repeat_inputs
from repeat_report import GROUPS, check_row, read


def peers(tool, raw, relaxed):
    from test_replays import run
    links = defaultdict(set)
    cmd = [tool, '--detail-peers'] if relaxed else [tool]
    for line in run(cmd, b''.join(raw)).stdout.splitlines():
        end, lag, flags = map(int, line.split())
        assert flags in (1, 2, 3)
        for i in range(end-5, end+1):
            links[i].add(i-lag)
            links[i-lag].add(i)
    return links


def choose(votes):
    # Compare signed sums of nine samples. Require the same dominant sign
    # at three consecutive positions including the current position.
    def sign(up, down):
        if max(up, down) < 32*9 or max(up, down) < 2*min(up, down):
            return 0
        return 1 if up > down else -1
    signs = {k: sign(*v) for k, v in votes.items()}
    keep = set()
    for key, value in signs.items():
        if not value:
            continue
        i, j, lag = key
        if all(signs.get((i+d, j+d, lag)) == value for d in (1, 2)):
            keep.update((i+d, j+d) for d in range(3))
    return keep


def follow(args, raw, timing, relaxed):
    from test_replays import run
    a, b = raw
    m, n = (peers(args.tool, lane, relaxed) for lane in raw)
    checks = set()
    for i, j in timing:
        if len(m[i]) != 1 or len(n[j]) != 1:
            continue
        lag = next(iter(m[i]))-i
        if n[j] != {j+lag}:
            continue
        for d in range(-2, 3):
            p, q = i+d, j+d
            if (m[p] == {p+lag} and n[q] == {q+lag} and
                    m[p+lag] == {p} and n[q+lag] == {q}):
                checks.add((p, q, lag))
    size = 256*144
    keys = sorted(checks)
    payload = b''.join(frame[:size] for p, q, d in keys
                       for frame in (a[p], a[p+d], b[q], b[q+d]))
    lines = run([args.patch], payload).stdout.splitlines() if checks else []
    votes = {key: tuple(map(int, line.split())) for key, line in zip(keys, lines, strict=True)}
    return timing & choose(votes), len(keys)


def review(args, row, data):
    from test_replays import decode
    name, q, a, b, path, x, y, edited, _, gop = row
    assert (data['case'], data['crf']) == (name, q)
    timing = set(map(tuple, data['peak64']['timing_positions']))
    assert len(timing) == sum(data['peak64']['timing'][:4])
    restored, checks, before, original = set(), 0, set(), 0
    if timing:
        with TemporaryDirectory() as directory:
            d = Path(directory)
            raw = [decode(encode(d, 'a', a, x, 20)), decode(encode(d, 'b', b, y, q, gop=gop))]
        def both(relaxed):
            forward, count = follow(args, raw, timing, relaxed)
            reverse, slots = follow(args, raw[::-1], {(j, i) for i, j in timing}, relaxed)
            assert count == slots and forward == {(i, j) for j, i in reverse}
            return forward, count
        before, original = both(False)
        restored, checks = both(True)
    # Score the change in the motion96 proposals only after making both decisions.
    ca, cb = Counter(map(bytes, a)), Counter(map(bytes, b))
    def score(restored):
        changes = [0]*5
        for i, j in restored:
            if j in edited:
                changes[2] += 1
            elif bytes(a[i]) != bytes(b[j]):
                changes[1] += 1
            elif ca[bytes(a[i])] == cb[bytes(b[j])] == 1:
                assert path[j] == i
                changes[0] += 1
            else:
                changes[3] += 1
                changes[4] += path[j] != i
        assert all(u <= v for u, v in zip(changes, data['peak64']['timing'][:5], strict=True))
        assert changes[0]+data['motion96']['kept'][0] <= data['sound'][0]
        return changes
    return dict(group=data['group'], case=name, crf=q, eligible=data['eligible'],
                rust=data['rust'], sound=data['sound'], kept=data['motion96']['kept'],
                candidates=len(timing), original_checks=original, original=score(before),
                patches=checks, restored=score(restored))


def run_study(args):
    if args.group in ('detail', 'followup'):
        if args.group == 'followup':
            from repeat_followup import fresh
        else:
            fresh = repeat_detail_inputs.fresh
        for row in fresh():
            data = inspect(args, row)
            check_row(data)
            yield review(args, row, data)
        return
    for group in GROUPS:
        data = {(r['case'], r['crf']): r for r in read(args.results, group, verbose=False)}
        cases = {'new': repeat_inputs.fresh, 'holdout': repeat_holdout.fresh}
        for row in (cases[group]() if group in cases else historical(group)):
            if row[0] == 'omit_second':
                continue
            yield review(args, row, data.pop(row[:2]))
        assert not data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff', 'tool', 'patch', 'results'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=('prior', 'detail', 'followup'))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    self_test()
    for high, low, count in ((288, 144, 3), (287, 0, 0), (288, 145, 0)):
        for vote in ((high, low), (low, high)):
            assert len(choose({(i, i+1, 17): vote for i in range(3)})) == count
    assert not choose({(i, i+1, 17): (300, 0) for i in (0, 1, 3)})
    for record in run_study(args):
        print(json.dumps(record, sort_keys=True), flush=True)
