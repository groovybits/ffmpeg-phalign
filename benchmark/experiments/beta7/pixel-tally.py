# SPDX-License-Identifier: LGPL-2.1-or-later
"""Summarize generated control data without rerunning the matchers."""
from collections import Counter
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent


def require(condition, what):
    if not condition:
        raise ValueError(what)


def rows(file, count):
    values = json.loads((ROOT / file).read_bytes())
    require(len(values) == len({r['name'] for r in values}) == count, file)
    return values


def stages(items, label):
    correct = sum(r[label]['correct'] for r in items)
    eligible = sum(r['eligible'] for r in items)
    errors = Counter(v[-1] for r in items for v in r[label]['failures'])
    print(f'  {label}: {correct}/{eligible} eligible, {eligible - correct} missed, '
          f'{errors["wrong"]}/{correct + errors.total()} wrong, {errors["ambiguous"]} ambiguous')
    for rule in ('wider', 'temporal', 'dual', 'strict'):
        changes = Counter()
        for item in items:
            base = item[label]
            extra = {tuple(x) for x in base[rule]}
            require(len(extra) == len(base[rule]), 'duplicate proposal')
            for key in ('wider', 'temporal', 'dual'):
                if rule == 'strict' or key == 'wider':
                    require(extra <= {tuple(x) for x in base[key]}, 'invalid proposal subset')
            local = Counter(row[-1] for row in extra)
            require(local['correct'] + base['correct'] <= item['eligible'], 'score too large')
            changes.update(local)
        print(f'    {rule:8} {changes["correct"]} correct, {changes["wrong"]} wrong, '
              f'{changes["ambiguous"]} ambiguous')


def planes(measures, actual):
    for r, base in zip(measures, actual, strict=True):
        require(r['name'] == base['name'], 'different control')
        require(r['web']['sha256'] == r['webGray']['sha256'] == base['web']['sha256'],
                'browser luma did not reproduce the web map')
        require(r['native']['sha256'] == r['webColor']['sha256'], 'chroma changed a pair')
        require((r['native']['sha256'] != base['native']['sha256']) ==
                (r['name'] == 'hold-across-19-47'), 'regional difference')
        for key, v in r.items():
            if key == 'name':
                continue
            require(v['correct'] == base['native']['correct'] + len(v['gained']) - len(v['lost']),
                    'unexpected luma score')
            require(v['wrong'] == [x[:2] for x in base['native']['failures'] if x[3] == 'wrong'],
                    'wrong identities changed')
            require(v['ambiguous'] == [x[:2] for x in base['native']['failures'] if x[3] == 'ambiguous'],
                    'ambiguous identities changed')
    for key in ('native', 'webGray', 'webColor', 'web', 'exact', 'rounded'):
        group = [item[key] for item in measures]
        gained = [tuple(p) for v in group for p in v['gained']]
        lost = [tuple(p) for v in group for p in v['lost']]
        print(f'{key:9} {sum(v["correct"] for v in group)} correct, '
              f'{len(gained)} extra ({len(set(gained))} coordinates), '
              f'{len(lost)} lost ({len(set(lost))} coordinates), '
              f'{sum(v["distances"] for v in group)} changed distances')


def motion(probes):
    for fresh in (False, True):
        offered = [r for r in probes if r['fresh'] == fresh and r['offered']]
        for target in ('clean', 'observable', 'identical'):
            def kind(r):
                if r['name'].startswith('clean-'):
                    return 'clean'
                return 'observable' if r['different'] else 'identical'
            group = [r for r in offered if kind(r) == target]
            print('fresh' if fresh else 'earlier', target, len(group), 'flagged',
                  {method: sum(r[method]['review'] for r in group) for method in ('fixed', 'tracked')})
    for r in probes:
        require(0 <= r['tracked']['changed'] <= r['tracked']['tiles'], r['name'])
        require(r['fixed']['changed'] == 0, r['name'])


def main():
    probes = rows('motion-results.json', 40)
    motion(probes)
    trials = rows('dual-results.json', 64)
    planes(rows('pixel-results.json', 12), trials[:12])
    challenge = rows('counter-results.json', 24)
    require(len({(r['name'].split('-')[0], r['i']) for r in challenge}) == 8, 'sites')
    for case in challenge:
        require((case['cleanSHA'] == case['editedSHA']) == case['sameFile'], 'changed file')
        require(not case['sameFile'] or case['sameCenter'], 'mismatched delivery')
        group = case['name'].split('-')[0] + '-19-47'
        baseline = next(r for r in trials if r['name'] == group)
        require(case['eligible'] + 1 == baseline['eligible'], group)
        for key in ('native', 'web'):
            site = [case['i'], case['j'], 'correct']
            reason = next((k for k in ('strict', 'temporal') if site in baseline[key][k]), 'none')
            require(reason == case['prior'][key], 'changed site')
            for i, j, label in case[key]['wider']:
                require((label == 'wrong') == ([i, j] == site[:2]), 'unexpected site')
    print('Altered deliveries, identical MP4s', [c['name'] for c in challenge if c['sameFile']])
    for key in ('native', 'web'):
        stages(challenge, key)
    for name, n in [('edits', 12), ('selected', 16), ('further', 24), ('other', 12)]:
        print(name)
        group = [r for r in trials if r['group'] == name]
        require(len(group) == n, name)
        if name in ('selected', 'further'):
            require({r['name'] for r in group} ==
                    {r['name'] for r in probes if r['fresh'] == (name == 'further')}, 'controls')
        for key in ('native', 'web'):
            stages(group, key)


if __name__ == '__main__':
    main()
