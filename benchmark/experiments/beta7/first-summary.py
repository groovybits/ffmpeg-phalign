# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit raw first-pass results. Include per-direction matches and rejected identities."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def require(value, label):
    if not value:
        raise ValueError(label)


def digest(obj):
    return sha256(json.dumps(obj, separators=(',', ':'), sort_keys=True).encode()).hexdigest()


def assess(case, pairs, flags):
    a, b = case['left'], case['right']
    eligible = {(i, b.index(k)) for i, k in enumerate(a) if a.count(k) == b.count(k) == 1}
    seen = set()
    held = dict(flags)
    require(len(held) == len(flags) and all(0 <= pos < len(pairs) for pos in held), 'bad flag')
    previous = (-1, -1)
    errors = []
    tally = Counter(eligible=len(eligible))
    for index, (i, j, d) in enumerate(pairs):
        require(previous[0] < i < len(a) and previous[1] < j < len(b) and 0 <= d <= 64, 'invalid row')
        previous = i, j
        if (i, j) in eligible:
            kind = 'correct'
            seen.add((i, j))
        else:
            kind = 'ambiguous' if a[i] == b[j] else 'wrong'
        tally[kind] += 1
        reason = held.get(index)
        if reason:
            require(reason in {'competing-picture', 'localized-change'}, 'unknown reason')
            tally['flagged_' + kind] += 1
        if reason or kind != 'correct':
            errors.append([i, j, d, kind, reason])
    tally['missed'] = len(eligible - seen)
    return tally, errors


def summarize(data):
    result = dict(engine=data['engine'], version=data['version'], groups={}, cases=[])
    keys = set()
    for case in data['cases']:
        name = case['name']
        require(name not in keys, 'duplicate case')
        keys.add(name)
        for stream, clock in [('left', 'at'), ('right', 'bt')]:
            times = case[clock]
            require(times == [round((i + 3 * (clock == 'bt' and name.startswith('clock-step-') and i >= 16))
                                    * 1_000_000 / 24) for i in range(len(case[stream]))], 'timing mismatch')
        group = 'additional' if case['side'] == 27 else 'initial'
        tally = result['groups'].setdefault(group, {})
        require(len(case['outcomes']) == len(case['native']) == 2, 'missing order')
        row = dict(name=name, digest=digest(case))
        for label in ('browser', 'native'):
            orders = []
            for k, trial in enumerate(case['outcomes']):
                current = trial['after'] if label == 'browser' else case['native'][k]
                original = trial['before'] if label == 'browser' else current
                flags = trial['webFlags' if label == 'browser' else 'nativeFlags']
                stats, exceptions = assess(case, current, flags)
                initial, _ = assess(case, original, [])
                stats['retry_gain'] = stats['correct'] - initial['correct']
                stats['retry_lost'] = len(set(map(tuple, original)) - set(map(tuple, current)))
                stats['retry_added'] = len(set(map(tuple, current)) - set(map(tuple, original)))
                if label == 'browser':
                    stats['retry_probes'] = trial['probes']
                orders.append((original, current, flags, stats, exceptions))
            require(orders[0] == orders[1], name + ' asymmetric ' + label)
            _, _, _, stats, exceptions = orders[0]
            tally.setdefault(label, Counter()).update(stats)
            row[label] = dict(correct=stats['correct'], missed=stats['missed'], exceptions=exceptions)
        result['cases'].append(row)
    require(len(keys) == 38, 'incomplete run')
    for group in result['groups'].values():
        for stats in group.values():
            for key in ('wrong', 'ambiguous', 'flagged_wrong', 'flagged_ambiguous', 'flagged_correct'):
                stats[key] += 0
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    report = summarize(json.loads(args.raw.read_bytes()))
    if args.verify:
        expected = json.loads(args.verify.read_bytes())
        require(all(report[k] == expected[k] for k in ('groups', 'cases')), 'comparison changed')
        print('Verified 38 cases including both directions, distances and review flags')
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
