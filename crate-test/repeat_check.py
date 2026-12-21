# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test repeat evidence on the existing two-slot proposals, without scoring them."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from dual_hints import authored_path, challenges, controls, encode, measure_with_report, reverse

WIDTH = 6
LIMIT = 64
KEYS = ('unique', 'wrong', 'modified', 'ambiguous', 'other_copy', 'shifted_edit')
ARMS = ('rust', 'native', 'native_reverse', 'edges', 'sound', 'gap_only',
        'kept', 'timing', 'unresolved')
SCANS = ('peak64', 'motion64', 'motion96')


def competitors(tool, raw):
    from test_replays import run
    spans = run([tool], b''.join(raw)).stdout.splitlines()
    marked = {k: set() for k in SCANS}
    for line in spans:
        end, lag, bits = map(int, line.split())
        assert WIDTH <= lag <= 96 and lag+WIDTH-1 <= end < len(raw)
        assert bits in (1, 2, 3)
        for t in range(end-WIDTH+1, end+1):
            marked['motion96'].update((t, t-lag))
            if lag <= LIMIT:
                marked['motion64'].update((t, t-lag))
                if bits & 1:
                    marked['peak64'].update((t, t-lag))
    return marked


def gaps(report):
    return [{i for i, reason in report[side+'_gaps'] if reason == 'possible_replay'}
            for side in ('left', 'right')]


def bracketed(pair, fixed, marks):
    # Nearest two released pairs on each side must agree on a single offset.
    # A candidate never acts as evidence for another candidate.
    i, j = pair
    for sign in (-1, 1):
        near = sorted((sign*(p-i), sign*(q-j), p, q) for p, q in fixed
                      if 0 < sign*(p-i) <= LIMIT and 0 < sign*(q-j) <= LIMIT)
        if len(near) < 2 or near[1][0] != near[0][0]+1:
            return False
        if any(a != b or p in marks[0] or q in marks[1] for a, b, p, q in near[:2]):
            return False
    return True


def partition(fixed, extra, flags, seen):
    def clean(masks):
        return {(i, j) for i, j in extra if i not in masks[0] and j not in masks[1]}
    combined = [a | b for a, b in zip(flags, seen, strict=True)]
    kept = clean(combined)
    timing = {pair for pair in extra-kept if bracketed(pair, fixed, combined)}
    unresolved = extra-kept-timing
    assert not fixed & extra and kept <= clean(flags)
    assert len(kept)+len(timing)+len(unresolved) == len(extra)
    return dict(gap_only=clean(flags), kept=kept, timing=timing, unresolved=unresolved)


def historical(group):
    for row in (controls() if group == 'diagonal' else challenges()):
        name, q, left, right, ids, x, y, edited = row
        path = authored_path(ids)
        events = []
        if name == 'loop_b':
            assert path[52:68] == [None]*16
            events = [68]
        elif name == 'loop_both':
            events = [68]
        elif name == 'hold':
            assert path[30:34] == [None]*4
            events = [34]
        elif name == 'two_cuts':
            events = [25, 53]
        elif name in ('late', 'joint'):
            events = [next(j for j, i in enumerate(ids) if i != j)]
        yield name, q, left, right, path, x, y, edited, events, None


def inspect(args, row):
    from test_replays import decode
    label, q, left, right, path, x, y, edited, events, gop = row
    with TemporaryDirectory() as directory:
        d = Path(directory)
        paths = [encode(d, 'a', left, x, 20), encode(d, 'b', right, y, q, gop=gop)]
        raw = [decode(p) for p in paths]
        assert list(map(len, raw)) == [len(left), len(right)]
        forward, slots, report = measure_with_report(args, paths, raw, d/'ab')
        back, swapped, other = measure_with_report(args, paths[::-1], raw[::-1], d/'ba')
        found = [competitors(args.tool, r) for r in raw]
    assert slots == swapped
    assert gaps(report) == gaps(other)[::-1]
    for name in forward.keys()-{'native'}:
        assert forward[name] == reverse(back[name]), (label, q, name)
    forward['native_reverse'] = reverse(back['native'])
    scans = {}
    for scan in SCANS:
        masks = [side[scan] for side in found]
        part = partition(forward['rust'], forward['sound'], gaps(report), masks)
        other_part = partition(back['rust'], back['sound'], gaps(other), masks[::-1])
        for key, pairs in part.items():
            assert pairs == reverse(other_part[key])
        scans[scan] = part
    assert scans['motion96']['kept'] <= scans['motion64']['kept'] <= scans['peak64']['kept']

    # Only the evaluator receives source pictures, edit labels and authoring order.
    a, b = [list(map(bytes, pictures)) for pictures in (left, right)]
    ca, cb = Counter(a), Counter(b)
    assert len(path) == len(b)
    assert all(i is None or j in edited or a[i] == b[j] for j, i in enumerate(path))
    gold = {(i, j) for j, i in enumerate(path) if i is not None and j not in edited
            and ca[a[i]] == cb[b[j]] == 1}
    assert len(gold) == sum(ca[f] == cb[f] == 1 and j not in edited for j, f in enumerate(b))
    def score(pairs):
        modified = {(i, j) for i, j in pairs if j in edited}
        wrong = {(i, j) for i, j in pairs-modified if a[i] != b[j]}
        repeated = pairs - gold - modified - wrong
        assert all(ca[a[i]] > 1 or cb[b[j]] > 1 for i, j in repeated)
        return [len(pairs & gold), len(wrong), len(modified), len(repeated),
                sum(path[j] != i for i, j in repeated), sum(path[j] != i for i, j in modified)]
    protected = (forward['primary'] - forward['supported']) & gold
    result = dict(group=args.group, case=label, crf=q, slots=slots, eligible=len(gold),
                  modified=len(edited), protected=sorted(protected),
                  sound_only=score(forward['sound'] - forward['edges']),
                  edges_only=score(forward['edges'] - forward['sound']))
    result.update({key: score(forward[key]) for key in ARMS if key in forward})
    for scan, part in scans.items():
        flagged = {(i, j) for i, j in forward['rust'] if i in found[0][scan] or j in found[1][scan]}
        result[scan] = dict(marked=[len(v[scan]) for v in found],
                            protected_lost=len(protected - part['kept']),
                            released_flags=score(flagged), timing_positions=sorted(part['timing']),
                            **{key: score(pairs) for key, pairs in part.items()})
    result['events'] = []
    for start, stop in zip(events, events[1:]+[len(b)]):
        entry = dict(start=start, stop=stop)
        arms = {k: forward[k] for k in ('rust', 'sound', 'edges')}
        arms.update({scan: part['kept'] for scan, part in scans.items()})
        for key, pairs in arms.items():
            matches = gold & (forward['rust'] | pairs)
            entry[key] = min((j-start for i, j in matches if start <= j < stop), default=None)
        result['events'].append(entry)
    return result


def self_test():
    pair = (15, 17)
    fixed = {(7, 9), (8, 10), (22, 24), (23, 25)}
    empty = [set(), set()]
    mark = [{15}, set()]
    assert partition(fixed, {pair}, empty, mark)['timing'] == {pair}
    assert partition(fixed, {pair}, empty, empty)['kept'] == {pair}
    assert partition(fixed, {pair}, mark, empty)['gap_only'] == set()
    for broken in [fixed-{(7, 9)}, fixed-{(7, 9)} | {(6, 8)},
                   fixed-{(23, 25)} | {(23, 26)}, fixed-{(23, 25)} | {(80, 82)}]:
        assert partition(broken, {pair}, empty, mark)['unresolved'] == {pair}
    assert partition(fixed, {pair}, empty, [{15}, {10}])['unresolved'] == {pair}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff', 'tool'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=('diagonal', 'curve', 'new', 'holdout'))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    self_test()
    if args.group == 'holdout':
        from repeat_holdout import fresh
        cases = fresh()
    elif args.group == 'new':
        from repeat_inputs import fresh
        cases = fresh()
    else:
        cases = historical(args.group)
    for example in cases:
        print(json.dumps(inspect(args, example), sort_keys=True), flush=True)
