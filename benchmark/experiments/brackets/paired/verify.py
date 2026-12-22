# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validate the fixed v41 replay and compare three diagnostic signals without media."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from design import HERE, CENTERS, GOLD, TARGETS, frozen, plan

METHODS = ('ideal', 'matched', 'ordinary')


def check(ok, why):
    if not ok:
        raise ValueError(why)


def audit(rows):
    ref, raw, old = {}, {}, frozen()
    expected = [(key, codec, gop, sign, list(positions)) for key, codec, gop, cases in plan()
                for sign, positions in cases]
    for r, spec in zip(rows, expected, strict=True):
        key, codec, gop, sign, positions = spec
        check(((r['title'], r['start']), r['codec'], r['gop'], r['sign'], r['edits']) == spec,
              'Missing or reordered case')
        check(len(r['streams']) == 2 and all(re.fullmatch('[0-9a-f]{64}', s)
              for s in [r['raw'], *r['streams']]), 'Invalid source digest')
        check(ref.setdefault(key, r['streams'][0]) == r['streams'][0], 'Changed reference')
        variant = key, sign, tuple(positions)
        check(raw.setdefault(variant, r['raw']) == r['raw'], 'Source edit drift across encoders')
        keys = list(range(0, 43, gop))
        types = r['types']
        check(r['keys'] == keys and len(types) == 43 and set(types) <= set('IBP')
              and [k for k, t in enumerate(types) if t == 'I'] == keys, 'GOP drift')
        pairs = r['pairs']
        check(pairs == sorted(map(list, set(map(tuple, pairs)))) and set(map(tuple, pairs)) <= set(GOLD),
              'Unexpected time, order or duplicate')
        if codec == 'h264' and len(positions) != 1 and key[0] != 'mobile':
            check((r['streams'], pairs) == old.pop((*key, gop, sign)), 'Frozen v41 map changed')
        check(len(r['scores']) == len(CENTERS), 'Missing score')
        for score in r['scores']:
            check(len(score) == 7 and all(type(s) is int and abs(s) <= 1000000 for s in score)
                  and 0 <= score[0] <= 90*176, 'Invalid correlation or support')
            check(sign or not any(score[:5]), 'Control differs from itself')
            check(score[0] or not any(score[1:5]), 'Evidence without changed cells')
    check(not old, 'Omitted map')


def group(r):
    if r['title'] == 'mobile':
        return 'Mobile '+r['codec']
    if r['codec'] == 'mpeg2video':
        return 'MPEG2 single' if len(r['edits']) == 1 else 'MPEG2 multi+clean'
    if len(r['edits']) == 1:
        return 'AVC single'
    return 'AVC G15' if r['gop'] == 15 else 'AVC G10/20'


def observations(r):
    accepted = {i for i, j in r['pairs']}
    for i, s in zip(CENTERS, r['scores'], strict=True):
        if i in accepted:
            yield i, i in r['edits'], [max(s[k:k+2]) for k in (1, 3, 5)]


def report(rows):
    audit(rows)
    # Descriptive, in-sample ceilings. Freeze on all correct interior pairs
    # on the 18 original AVC deliveries. Include prediction spillover.
    calibration = [values for r in rows if group(r) in ('AVC G15','AVC G10/20')
                   for _, wrong, values in observations(r) if not wrong]
    caps = list(map(max, zip(*calibration)))
    summary = defaultdict(Counter)
    targets = []
    for r in rows:
        name = group(r)
        s = summary[name]
        good = sum(i not in r['edits'] for i, j in r['pairs'])
        s.update(cases=1, eligible=len(GOLD)-len(r['edits']), good=good, edits=len(r['edits']),
                 wrong=len(r['pairs'])-good)
        for i, wrong, values in observations(r):
            s['tested_wrong' if wrong else 'tested_good'] += 1
            for method, value, cap in zip(METHODS, values, caps, strict=True):
                if value > cap:
                    s[method+('_caught' if wrong else '_lost')] += 1
        target = TARGETS.get((r['title'],r['start']))
        if target and r['sign'] == target[0]:
            i = target[1]
            score = r['scores'][CENTERS.index(i)]
            targets.append((name, r['start'], i, i in {n for n, _ in r['pairs']}, score))
    print('Calibration', len(calibration), dict(zip(METHODS, caps)))
    for name, s in summary.items():
        check(s['tested_wrong'] == s['wrong'], 'Unscored false positive')
        print(name, dict(s))
    for line in targets:
        print('target', *line)
    return caps, summary, targets


def verify_context(rows, contexts, toggles):
    from context import cases
    original = {tuple(r['edits']): r for r in rows
                if r['start'] == 48 and r['codec'] == 'h264' and r['sign'] >= 0}
    unique = {}
    def changed(r):
        planes = r['changed_yuv']
        check(len(planes) == 3 and all(len(p) == 43 and all(type(n) is int and 0 <= n <= size
              for n in p) for p, size in zip(planes, (337920,84480,84480))), 'Bad sample counts')
        return [i for i, samples in enumerate(zip(*planes)) if any(samples)]
    for ids, row in zip(cases(), contexts, strict=True):
        check(ids == row['edits'] and row['keys'] == [0,15,30] and row['types'] == original[()]['types'],
              'Changed context or GOP')
        check(len(row['streams']) == 2 and row['streams'][0] == original[()]['streams'][0]
              and all(re.fullmatch('[0-9a-f]{64}', h) for h in [*row['streams'],row['center']]),
              'Changed reference or malformed digest')
        if tuple(ids) in original:
            saved = original[tuple(ids)]
            check(all(row[k] == saved[k] for k in ('streams','pairs','keys','types')), 'Replay mismatch')
        # These are observed maps, separate from the source truth used by the runner.
        missing = {11,13,15,45} if 11 in ids else {11,13,15,33,45}
        check(row['pairs'] == [[i,j] for i,j in GOLD if i not in missing], 'Context map drift')
        check((28 in changed(row)) == bool(11 in ids or 33 in ids), 'Unexpected center change')
        state = 11 in ids, 33 in ids
        check(unique.setdefault(state, row['center']) == row['center'], 'Late edit changed center')
    check(len(set(unique.values())) == 4, 'Missing distinct center')
    controls = [ids for ids in cases() if 33 not in ids]
    for ids, r in zip(controls, toggles, strict=True):
        check(r['fixed'] == ids and changed(r) == [28], 'Isolated edit spread')
        values = [plane[28] for plane in r['changed_yuv']]
        check(values == ([34369,4590,5685] if 11 in ids else [21525,2983,3555]), 'Center count drift')
        check(r['score'] == (toggles[2] if 11 in ids else toggles[0])['score'], 'Late score change')
    check(toggles[0]['score'] == original[(33,)]['scores'][CENTERS.index(33)], 'Single-edit drift')
    print('Crew 48: 8 contexts, 4 distinct centers, 4 isolated edits affecting only B28')


def read(root, name):
    return [json.loads(s) for s in (root/(name+'.jsonl')).read_text().splitlines()]


if __name__ == '__main__':
    folder = Path(sys.argv[1]) if len(sys.argv) == 2 else HERE
    rows = read(folder,'measurements')
    report(rows)
    verify_context(rows, read(folder,'context'), read(folder,'isolate'))
