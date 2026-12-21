# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tabulate generated comparisons without combining known and observed maps."""
from collections import Counter
import json
from pathlib import Path
import sys

RULES = ('rise', 'quiet', 'strong', 'union')
SCALES = ('native_review', 'thumb_review')


def rules(scale):
    return RULES + (('tile', 'combined') if scale == 'thumb_review' else ())


def read(root, group, size):
    rows = [json.loads(line) for line in (root / (group+'.jsonl')).read_text().splitlines()]
    assert len(rows) == size == len({(r['case'],r['crf'],r['gop']) for r in rows})
    for r in rows:
        assert r['group'] == group
        assert r['rust'][0] + r['sound'][0] <= r['eligible']
        if group != 'late':
            assert r['eligible'] + r['modified'] == 90
        if r['modified']:
            ctrl = r['paired_control']
            assert 0 <= ctrl['triplet_equal'] <= ctrl['frame_equal'] <= ctrl['plane_equal']
            assert ctrl['plane_equal'] <= ctrl['patch_equal'] <= r['modified']
            assert ctrl['frame_equal'] <= ctrl['thumb_uv_equal'] <= r['modified']
            assert ctrl['bitstream_equal'] <= ctrl['clip_equal'] <= 1
            assert ctrl['triplet_equal'] <= ctrl['native_uv_triplet'] <= ctrl['thumb_uv_triplet']
            if ctrl['clip_equal']:
                assert ctrl['frame_equal'] == r['modified']
        for scale in SCALES:
            assert r[scale]['alone']['examined'] <= r[scale]['fixed']['examined']
            for name, sub in r[scale].items():
                assert sub['protected_context'] <= r['protected']
                if name == 'known':
                    assert sub['examined'] == 86  # Ends of the two runs, including the cut.
                else:
                    mapped = r['sound' if name == 'extra' else 'rust']
                    assert sub['clean_context'] <= mapped[0] and sub['edit_context'] <= mapped[2]
                    assert sub['examined'] <= sum(mapped[:4])
                assert sub['clean_context'] + sub['edit_context'] <= sub['examined']
                for key in rules(scale):
                    scores = sub[key]
                    assert scores['protected_lost'] <= min(sub['protected_context'], scores['clean_flags'])
                    assert scores['clean_flags'] <= sub['clean_context']
                    assert scores['localized'] <= scores['edit_flags'] <= sub['edit_context']
                for metric in ('clean_flags','edit_flags','localized','protected_lost'):
                    assert max(sub[k][metric] for k in ('quiet','strong')) <= sub['union'][metric]
                    assert sub['union'][metric] <= sum(sub[k][metric] for k in ('quiet','strong'))
                    if scale == 'thumb_review':
                        combined = sub['combined'][metric]
                        assert combined >= max(sub['union'][metric], sub['tile'][metric])
                        assert combined <= sub['union'][metric] + sub['tile'][metric]
    return rows


def aggregate(rows, *keys):
    result = Counter()
    for r in rows:
        for k in keys:
            r = r[k]
        result.update({k: v for k, v in r.items() if type(v) is int})
    return dict(result)


def summary(name, rows, compact=False):
    edits = sum(r['modified'] for r in rows)
    gold = sum(r['eligible'] for r in rows)
    print(name, 'comparisons', len(rows), 'eligible', gold, 'modified', edits)
    if edits:
        print('  unchanged vs paired control', aggregate([r for r in rows if r['modified']], 'paired_control'))
    if not compact:
        for field in ('rust','native','native_reverse','sound'):
            v = [sum(c) for c in zip(*(r[field] for r in rows), strict=True)]
            print(' ', field, v, 'total', sum(v[:4]), 'wrong index', v[1]+v[4]+v[5],
                  'missed', gold-v[0] if field != 'sound' else 'n/a')
    for scale in SCALES:
        for scope in rows[0][scale]:
            if compact and scope != 'known':
                continue
            print(' ', scale, scope, aggregate(rows,scale,scope))
            for key in rules(scale):
                stats = aggregate(rows,scale,scope,key)
                print('   ', key, *(stats[k] for k in
                      ('localized','edit_flags','clean_flags','protected_lost')))


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit('Enable assertions and give the results folder')
    root = Path(sys.argv[1])
    prior = read(root, 'prior', 20)
    new = read(root, 'new', 20)
    print('Columns per rule: localized edits, flagged edits, flagged clean, lost protected')
    summary('late', read(root, 'late', 2))
    summary('prior', prior)
    summary('prior weak', [r for r in prior if r['case'] == 'weak_cr'])
    summary('prior strong', [r for r in prior if r['case'].startswith('flash_')])
    summary('new', new)
    for q in (27, 35):
        summary('new CRF '+str(q), [r for r in new if r['crf']==q])
    independent = read(root, 'extra', 12)
    summary('independent', independent)
    for gop, scene in [(16, 'trace'), (23, 'pan')]:
        summary('independent '+scene, [r for r in independent if r['gop']==gop])
    single = read(root, 'single', 38)
    assert len([r for r in single if r['case'] == 'shared']) == 2
    for label in ('2x2-12', '3x4-24', '6x6-48'):
        selected = [r for r in single if r['case'].startswith(label + '@')]
        assert {(r['crf'], r['case']) for r in selected} == {
            (q, label + '@' + str(j)) for q in (27,35) for j in range(27,33)}
        assert all(r['modified'] == 1 for r in selected)
        summary('isolated '+label, selected, compact=True)
    edited = [r for r in single if r['modified']]
    summary('isolated all', edited)
    for matched in (1, 0):
        group = [r for r in edited if r['paired_control']['bitstream_equal'] == matched]
        if group:
            summary('isolated byte-equal' if matched else 'isolated stream differs', group)
            medium = [r for r in group if r['case'].startswith('3x4-24@')]
            if medium:
                summary('medium '+('erased' if matched else 'surviving'), medium)
    for label in ('2x2-12', '3x4-24', '6x6-48'):
        for q in (27, 35):
            group = [r for r in edited if r['case'].startswith(label+'@') and r['crf'] == q]
            print('identical bitstreams', label, q,
                  sum(r['paired_control']['bitstream_equal'] for r in group), 'of', len(group))
    for label in sorted({r['case'] for r in new}):
        summary(label, [r for r in new if r['case']==label], compact=True)
