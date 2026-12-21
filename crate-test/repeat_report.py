# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validate generated replay counts, compare equal budgets and report recovery delay."""
import argparse
import json
from pathlib import Path
from statistics import median

from repeat_check import ARMS, KEYS, SCANS, self_test
import repeat_inputs
import repeat_holdout
import repeat_detail_inputs
import repeat_followup

GROUPS = {
    'diagonal': ('clean joint video_cut audio_cut shift mute loop replace hold ticker early late'.split(), (31, 37)),
    'curve': ('clean joint two_cuts late blend5 blend25 dissolve loop_b loop_both luma_mark chroma_mark'.split(),
              (29, 38)),
    'new': (repeat_inputs.NAMES, (27, 38)),
    'holdout': (repeat_holdout.NAMES, repeat_holdout.RATES),
}


def check_counts(c):
    assert len(c) == len(KEYS) and all(type(n) is int and n >= 0 for n in c)
    assert c[4] <= c[3] and c[5] <= c[2]


def add(*vectors):
    return [sum(v) for v in zip(*vectors, strict=True)]


def subset(a, b):
    return all(x <= y for x, y in zip(a, b, strict=True))


def check_row(r):
    first, second, redirected = r['slots']
    assert 0 <= redirected <= second <= first
    for k in (*ARMS[:5], 'edges_only', 'sound_only'):
        check_counts(r[k])
        assert r[k][0] <= r['eligible'] and r[k][2] <= r['modified']
    assert add(r['sound'], r['edges_only']) == add(r['edges'], r['sound_only'])
    for strategy in ('sound', 'edges'):
        assert r['rust'][0] + r[strategy][0] <= r['eligible']
        assert r['rust'][2] + r[strategy][2] <= r['modified']
    last = r['sound']
    for scan in SCANS:
        t = r[scan]
        for k in (*ARMS[5:], 'released_flags'):
            check_counts(t[k])
        assert t['gap_only'] == r['peak64']['gap_only'] and subset(t['gap_only'], r['sound'])
        assert subset(t['kept'], last) and subset(t['kept'], t['gap_only'])
        last = t['kept']
        assert add(t['kept'], t['timing'], t['unresolved']) == r['sound']
        assert subset(t['released_flags'], r['rust'])
        assert len(t['timing_positions']) == sum(t['timing'][:4])
        assert 0 <= t['protected_lost'] <= len(r['protected'])
        assert len(t['marked']) == 2 and min(t['marked']) >= 0
    for event in r['events']:
        for key in ('rust', 'edges', 'sound', *SCANS):
            v = event[key]
            assert v is None or 0 <= v < event['stop'] - event['start']
        limit = event['stop'] - event['start']
        waits = [event[k] if event[k] is not None else limit for k in ('sound', *SCANS, 'rust')]
        assert waits == sorted(waits)


def read(root, group, *, verbose=True):
    names, rates = GROUPS[group]
    data = list(map(json.loads, (root/(group+'.jsonl')).read_text().splitlines()))
    assert sorted((r['case'], r['crf']) for r in data) == sorted((n, q) for n in names for q in rates)
    for row in data:
        assert row['group'] == group
        check_row(row)
    if group == 'new':
        # Two edit histories give the same A/V streams. Report the alternative
        # copy labels, then count this media only once in the main results.
        for q in rates:
            first, second = [next(r for r in data if r['case'] == name and r['crf'] == q)
                             for name in ('omit_first', 'omit_second')]
            assert first['events'] == second['events'] and first['slots'] == second['slots']
            def check_twins(a, b):
                assert a[:4] == b[:4] and a[4]+b[4] == a[3]
            for key in ARMS[:5]:
                check_twins(first[key], second[key])
            for scan in SCANS:
                assert first[scan]['timing_positions'] == second[scan]['timing_positions']
                for key in ARMS[5:]:
                    check_twins(first[scan][key], second[scan][key])
            if verbose:
                print('Omission audit', q, 'identical inputs, alternative copy labels',
                      first['sound'][4], second['sound'][4], 'of', first['sound'][3])
        data = [r for r in data if r['case'] != 'omit_second']
    return data


def report(group, rows):
    print(group, len(rows), 'comparisons, eligible', sum(r['eligible'] for r in rows),
          'candidate budget', add(*(r['slots'] for r in rows)))
    for key in (*ARMS[:5], 'sound_only', 'edges_only'):
        print(' ', key, add(*(r[key] for r in rows)))
    print('  gap_only', add(*(r['peak64']['gap_only'] for r in rows)))
    for scan in SCANS:
        print(' ', scan, 'protected losses', sum(r[scan]['protected_lost'] for r in rows))
        for key in ('kept', 'timing', 'unresolved', 'released_flags'):
            print('   ', key, add(*(r[scan][key] for r in rows)))
    for key in ('rust', 'edges', 'sound', *SCANS):
        events = [e[key] for r in rows for e in r['events']]
        found = [x for x in events if x is not None]
        print('  recovery', key, len(found), '/', len(events), 'median and max frames',
              (median(found), max(found)) if found else None)
    for row in rows:
        print(' ', row['case'], row['crf'], 'proposed', row['sound'],
              'kept', *(row[scan]['kept'] for scan in SCANS))


def detail_results(root):
    prior = {(g, r['case'], r['crf']): r for g in GROUPS for r in read(root, g, verbose=False)}
    for group, family in [('prior', None), ('detail', repeat_detail_inputs),
                          ('followup', repeat_followup)]:
        rows = list(map(json.loads, (root/(group+'.jsonl')).read_text().splitlines()))
        expected = set(prior) if family is None else {
            (group, name, q) for name in family.NAMES for q in family.RATES}
        for r in rows:
            key = r['group'], r['case'], r['crf']
            expected.remove(key)
            for label in ('rust', 'sound', 'kept'):
                check_counts(r[label])
            if family is None:
                source = prior[key]
                for label in ('eligible', 'rust', 'sound'):
                    assert r[label] == source[label]
                assert r['kept'] == source['motion96']['kept']
                assert r['candidates'] == len(source['peak64']['timing_positions'])
            for label in ('original', 'restored'):
                c = r[label]
                assert len(c) == 5 and all(type(n) is int and n >= 0 for n in c)
                assert c[4] <= c[3] and sum(c[:4]) <= r['candidates']
                assert subset(add(r['kept'][:5], c), r['sound'][:5])
            assert r['rust'][0]+r['sound'][0] <= r['eligible']
        assert not expected
        print('Detail test', group, len(rows), 'comparisons', sum(r['eligible'] for r in rows), 'eligible')
        for label in ('rust', 'sound', 'kept', 'original', 'restored'):
            print(' ', label, add(*(r[label] for r in rows)))
        for r in rows:
            if r['candidates']:
                print(' ', r['group'], r['case'], r['crf'], 'candidates', r['candidates'],
                      'patch checks', r['original_checks'], r['patches'],
                      'restored', r['original'], r['restored'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--detail', action='store_true', help='Validate the additional detail trials')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    self_test()
    print('Counts:', *KEYS)
    if args.detail:
        detail_results(args.results)
    else:
        for name in GROUPS:
            report(name, read(args.results, name))
