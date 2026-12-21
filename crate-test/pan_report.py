# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check timing counts and independently compare the two color diagnostics."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from pan_check import cases, check
from triplet_check import annotation, decode_both, encode, overlap, symmetric


def total(items):
    result = Counter()
    for row in items:
        result.update(row)
    return result


def summary(root, group):
    rows = list(map(json.loads, (root/(group+'.jsonl')).read_text().splitlines()))
    assert len(rows) == len({(r['case'], r['crf']) for r in rows}) == (2 if group == 'late' else 6)
    for r in rows:
        assert r['group'] == group
        for method in ('rust', 'proposed', 'native', 'native_reverse'):
            v = r[method]
            assert v['accepted'] == sum(v[k] for k in ('correct', 'wrong', 'modified', 'ambiguous'))
            assert v['correct']+v['missed'] == r['eligible']
        assert r['proposed']['correct'] <= r['rust']['missed']
        for scope, methods in r['views'].items():
            for method, data in methods.items():
                c = Counter(data)
                assert c['localized'] + c['elsewhere'] + c['erased_flags'] == c['flags']
                assert c['localized'] <= c['changed'] <= c['edits'] <= r['edits']
                assert c['changed'] + c['erased'] == c['edits']
                assert c['protected_lost'] <= c['protected'] <= r['protected']
                assert c['false'] <= c['clean'] <= r['eligible']
                assert c['motion_correct'] <= c['locked'] <= c['centers']
                assert c['flags'] + c['false'] + c['ambiguous_flags'] <= c['locked']
                if scope == 'known':
                    assert c['centers'] == 86 and c['clean']+c['edits'] == 86
                    assert c['erased'] == r['erased'] and c['edits'] == r['edits']
                else:
                    source = r['proposed' if scope == 'extra' else 'rust']
                    assert c['clean'] <= source['correct'] and c['edits'] <= source['modified']
    print(group, 'comparisons', len(rows), 'eligible', sum(r['eligible'] for r in rows),
          'edits', sum(r['edits'] for r in rows), 'equal', sum(r['erased'] for r in rows),
          'protected', sum(r['protected'] for r in rows))
    for method in ('rust', 'native', 'native_reverse', 'proposed'):
        counts = total(r[method] for r in rows)
        if method == 'proposed':
            del counts['missed']  # Additional candidates, not a standalone match map.
        print(' ', method, dict(counts))
    for scope, methods in rows[0]['views'].items():
        for method in methods:
            counts = total(r['views'][scope][method] for r in rows)
            print(' ', scope, method, dict(counts))
    return rows


def companion(raw, i, j, p, x, y):
    # Mean absolute difference on the other color plane at the winning patch.
    # This is a post-hoc observation, with no effect on flags or localization.
    start = 256*144+(1-p)*128*72+y*128+x
    return sum(abs(raw[0][i][k]-raw[1][j][k])
               for row in range(3) for col in range(3)
               for k in (start+row*128+col,))/9


def compare(args, group, rows):
    # Re-encode only the two panning scenes. Check which previously localized
    # edits were also localized by the motion rule, on identical input bytes.
    tally = Counter()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for ix, ((gop, case), r) in enumerate(zip(cases(group), rows, strict=True)):
            name, q, a, b, ids, x, y, marks = case
            assert (name, q) == (r['case'], r['crf'])
            if ix == 0:
                ref = decode_both(encode(root, 'a', a, x, 20))
            test = decode_both(encode(root, str(ix), b, y, q, gop=gop))
            if name == 'shared':
                clean = test[0]
            pairs = {(i, j) for j, i in enumerate(ids)}
            edits = annotation(a, b, ids, marks)
            raw = [ref[0], test[0]]
            old = symmetric(args.tile, 'thumb', ref[1]['thumb'], test[1]['thumb'], pairs)
            new = check(args.tool, 'estimate', raw, pairs)
            assert old.keys() == new.keys()
            result = Counter()
            for (i, j), votes in sorted(old.items()):
                _, _, _, score, sign, plane, cx, cy = new[i, j]
                if score:
                    other = companion(raw, i, j, plane, cx, cy)
                    print('   peak', name, q, i, j, plane, cx, cy,
                          'marked' if j in edits else 'unmarked', 'other plane MAE', round(other, 2))
                old_flag = any(v[0] for v in votes[1:])
                if j not in edits:
                    result['old_false'] += old_flag
                    result['new_false'] += bool(score)
                elif test[0][j] == clean[j]:
                    result['equal'] += 1
                    result['old_equal_flags'] += old_flag
                    result['new_equal_flags'] += bool(score)
                else:
                    before = any(v[0] and overlap('thumb', edits[j], v, 2 if k == 3 else 1)
                                 for k, v in enumerate(votes) if k)
                    after = bool(score) and overlap('native', edits[j], (score, sign, plane, cx, cy))
                    result['old_hit'] += before
                    result['new_hit'] += after
                    result['both'] += before and after
            expected = Counter(r['views']['known']['estimate'])
            assert result['equal'] == expected['erased']
            assert result['new_hit'] == expected['localized']
            assert result['new_false'] == expected['false']
            assert result['new_equal_flags'] == expected['erased_flags']
            print('  overlap', name, q, dict(result))
            tally.update(result)
    print(group, 'overlap', dict(tally))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'tile', 'tool', 'results'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    for cohort in ('pan', 'trace', 'late', 'reverse'):
        data = summary(args.results, cohort)
        if cohort in ('pan', 'reverse'):
            compare(args, cohort, data)
