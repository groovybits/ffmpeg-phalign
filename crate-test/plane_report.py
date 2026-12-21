# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validate the six color-plane trials and summarize timing and edit flags."""
import argparse
from collections import Counter
import json
from pathlib import Path

from plane_check import MODES, RULES, SCENES, self_test

CONTROLS = {
    'pan': (('shared', 'pan-cb-24', 'pan-cb-48'), (25, 34)),
    'reverse': (('shared', 'reverse-cr-24', 'reverse-cr-48'), (27, 36)),
    'trace': (('shared', 'trace-cb-24', 'trace-cb-48'), (25, 34)),
    'late': (('late',), (31, 37)),
}
METHODS = ('rust', 'native', 'native_reverse', 'proposed')
STATS = ('centers', 'locked', 'clean', 'changed', 'equal', 'protected')
FLAGS = ('localized', 'lost', 'elsewhere', 'equal_flags', 'ambiguous_flags', 'protected_lost')


def check_view(row, scope, view):
    assert set(view) == {'stats', *RULES}
    s = Counter(view['stats'])
    assert s.keys() <= set(STATS)
    assert s['protected'] <= row['protected'] and s['protected'] <= s['clean']
    assert s['locked'] <= s['centers']
    edited = s['changed'] + s['equal']
    ambiguous = s['centers'] - s['clean'] - edited
    assert s['equal'] <= row['equal'] and s['changed'] <= row['edits'] - row['equal']
    if scope == 'known':
        # Two continuous stretches of picture pairs each lose two endpoints.
        assert s['centers'] == 86 and edited == row['edits'] and ambiguous == 0
    else:
        source = row['proposed' if scope == 'extra' else 'rust']
        assert s['clean'] <= source['correct'] and edited <= source['modified']
        assert 0 <= ambiguous <= source['ambiguous']
    for name in RULES:
        c = Counter(view[name])
        assert c.keys() <= set(FLAGS)
        assert c['lost'] <= s['clean'] and c['protected_lost'] <= min(s['protected'], c['lost'])
        assert c['localized'] + c['elsewhere'] <= s['changed']
        assert c['equal_flags'] <= s['equal'] and c['ambiguous_flags'] <= ambiguous
        assert sum(c.values()) - c['protected_lost'] <= s['locked']
    # The other plane cannot have MAE <= 6 and absolute mean shift >= 10.
    assert Counter(view['quiet']) + Counter(view['both']) == Counter(view['either'])
    assert Counter(view['either']) <= Counter(view['motion'])


def load(root, scene):
    rows = list(map(json.loads, (root / (scene + '.jsonl')).read_text().splitlines()))
    modes, rates = CONTROLS.get(scene, (MODES, (26, 37)))
    assert sorted((r['case'], r['crf']) for r in rows) == sorted((m, q) for m in modes for q in rates)
    for r in rows:
        assert r['scene'] == scene
        assert r['edits'] == (0 if r['case'] in ('shared', 'late') else 10)
        assert 0 <= r['equal'] <= r['edits']
        assert r['eligible'] + r['edits'] == (82 if scene == 'late' else 90)
        for method in METHODS:
            c = r[method]
            assert all(isinstance(n, int) and n >= 0 for n in c.values())
            assert c['accepted'] == sum(c[k] for k in ('correct', 'modified', 'ambiguous', 'wrong'))
            assert c['correct'] <= r['eligible'] and c['modified'] <= r['edits']
        assert r['rust']['correct'] + r['proposed']['correct'] <= r['eligible']
        assert r['rust']['modified'] + r['proposed']['modified'] <= r['edits']
        assert 0 <= r['protected'] <= r['proposed']['correct']
        views = r['views']
        assert views.keys() == ({'alone', 'fixed', 'extra'} |
                                ({'known'} if scene != 'late' else set()))
        for scope, view in views.items():
            assert all(isinstance(n, int) and n >= 0 for data in view.values() for n in data.values())
            check_view(r, scope, view)
        for key in ('stats', *RULES):
            fixed = Counter(views['fixed'][key])
            assert Counter(views['alone'][key]) <= fixed
            if 'known' in views:
                assert fixed + Counter(views['extra'][key]) <= Counter(views['known'][key])
    return rows


def totals(rows):
    out = Counter()
    for row in rows:
        out.update(row)
    return out


def report(label, rows, detail=True):
    if detail:
        print(label, len(rows), 'comparisons', {k: sum(r[k] for r in rows)
                                                for k in ('eligible', 'edits', 'equal', 'protected')})
        for method in METHODS:
            c = totals(r[method] for r in rows)
            if method != 'proposed':
                c['missed'] = sum(r['eligible'] for r in rows) - c['correct']
            print(' ', method, dict(c))
    for scope in ('known', 'alone', 'fixed', 'extra') if detail else ('known', 'alone'):
        if scope not in rows[0]['views']:
            continue
        counts = [totals(r['views'][scope][key] for r in rows) for key in ('stats', *RULES)]
        parts = ['/'.join(str(c[k]) for k in keys) for c, keys in zip(counts, (STATS,) + (FLAGS,)*len(RULES))]
        print(' ', label, scope, *parts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    self_test()
    groups = {scene: load(args.results, scene) for scene in (*CONTROLS, *SCENES)}
    print('Each view gives', '/'.join(STATS), 'then', ', '.join(RULES), 'each as', '/'.join(FLAGS))
    for name, rows in groups.items():
        report(name, rows)
    fresh = [r for scene in SCENES for r in groups[scene]]
    report('fresh', fresh)
    for mode in MODES:
        report(mode, [r for r in fresh if r['case'] == mode], False)
    for q in (26, 37):
        report(f'crf{q}', [r for r in fresh if r['crf'] == q], False)
