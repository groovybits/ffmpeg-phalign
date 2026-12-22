# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit a replay against v40. Uses only the Python standard library."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'prediction'
sys.path.insert(0, str(PRIOR))
from verify_prediction import GOLD, GOP, check, coords, label, maps, read

# Hash the archived comparisons, including their stream digests and exact maps.
FILES = {
    'fresh': ('fresh.jsonl', '6e1affb4e1642589e380319bf08951bdef33644c22399f25933e9ea7443ede8c'),
    'profiles': ('trial.jsonl', '87f5d65ab532f9ad7bb7d29bde04bd5ec9719b988aeeef5b3ab5e20334568a02'),
    'adjacent': ('trial-adjacent.jsonl', '78b73d40cb0819bdc92b3a0b9a684a56527cbcdb4d83c75662c8a15f8d0a81df'),
    'qp': ('trial-qp.jsonl', '43efab3d8560100e5a942f4dbf64b8be1a65652180470c10d412fc36e6dbd810'),
    'extra': ('extra.jsonl', '1cb2adb349ece79331eea8fab928a853f4ab607c5fa415c9b4670b7ac90f0acc'),
    'single': ('single.jsonl', '1129093d594328c1408aeb22d89f55b9ee3ab5cd03e3dcb6b4b8c6a34157d74f'),
    'brackets': ('brackets.json', 'd7e1279a9a478290a0f5f0f0af68cf6937e153e277732eff4da3833ffd88c63f'),
    'cross': ('trial-cross.jsonl', 'bff2ddf02981b00ab41997e585964afe5938cb74c0691cda3f35a3a6a70c94c2'),
}
ENCODES = ('profiles', 'adjacent', 'qp')
# (name, start, signed blend percentage) -> (reference, delivery).
TARGET = {('crop.crew.crew.different', 192, -1): (10, 10),
          ('crop.crew.crew.different', 48, 1): (33, 28)}
OUTPUT = {'pairs', 'wrong', 'ticker'}


def frozen(group):
    name, digest = FILES[group]
    data = (PRIOR / name).read_bytes()
    check(sha256(data).hexdigest() == digest, 'Changed v40 file ' + name)
    if group == 'brackets':
        return json.loads(data)['cases']
    return [json.loads(line) for line in data.splitlines()]


def edits(group, row):
    if group == 'single':
        i, dose = row['case'][-2:]
        return {p for p in GOLD if dose and p[0] == i}
    if group == 'brackets':
        return {tuple(h['pair']) for h in row['holes'] if row['dose']}
    if group == 'cross':
        original = next(r for r in frozen('profiles')
                        if r['profile'] == 'g15' and label(r) == label(row))
        mixed = coords(original['edits'])
        if row['swap']:
            i, j, kind = row['swap']
            mixed = {(i, j)} if kind == 'edited' else mixed - {(i, j)}
        return mixed
    return coords(row['edits'])


def inputs(row):
    return {k: v for k, v in row.items() if k not in OUTPUT | {'before', 'after', 'holes'}}


def validate(group, old, new):
    check(set(new) == set(inputs(old)) | OUTPUT and inputs(old) == inputs(new), 'Input drift')
    mixed = edits(group, old)
    before = coords(old.get('after', old.get('pairs')))
    check(before <= GOLD and before & mixed == coords(old['wrong']), 'Changed v40 labels')
    after = maps(new, mixed)
    check(not (after - before), f'New coordinates {sorted(after-before)}')
    lost = before - after - mixed
    check(not lost, f'Lost correct coordinates {sorted(lost)}')
    if 'ticker' in old:
        check(coords(old['ticker']) & after == coords(new['ticker']), 'Ticker attribution changed')
    return mixed, after, before - after


def audit(folder, groups):
    scores, targets, controls = {}, {}, {}
    for group in groups:
        trial = read(folder / (group + '.jsonl'))
        for n, (old, new) in enumerate(zip(frozen(group), trial, strict=True), 1):
            try:
                mixed, after, removed = validate(group, old, new)
            except ValueError as exc:
                raise ValueError(f'{group} row {n} {exc}') from exc
            key = group
            if group == 'brackets':
                key = 'challenge' if mixed else 'clean'
            elif group == 'single':
                key = old['case'][0]
            elif group in ENCODES:
                key = 'all encodes'
                profile = old['profile']
                if label(old) in TARGET:
                    pair = TARGET[label(old)]
                    check(pair in coords(old['wrong']), 'Missing v40 target')
                    targets.setdefault(profile, {})[label(old)] = pair in removed
                if profile == 'g15':
                    controls.setdefault(label(old), []).append(new['pairs'])
            elif group == 'cross' and not old['swap']:
                controls.setdefault(label(old), []).append(new['pairs'])
            scores.setdefault(key, Counter()).update(
                cases=1, eligible=len(GOLD-mixed), correct=len(after-mixed), mixed=len(mixed),
                old_wrong=len(old['wrong']), wrong=len(after & mixed), rejected=len(removed))
    if {'profiles', 'cross'} <= set(groups):
        check(len(controls) == 10 and all(len(v) == 2 and v[0] == v[1] for v in controls.values()),
              'Raw and source maps differ')
    if set(ENCODES) <= set(groups):
        check(set(targets) == set(GOP), 'Missing GOP')
    for profile, decisions in targets.items():
        check(set(decisions) == set(TARGET), 'Missing target')
        print(profile, 'rejected', [TARGET[k] for k in TARGET if decisions[k]])
    if targets:
        for k, pair in TARGET.items():
            print('Crew', k[1], pair, 'rejected', sum(d[k] for d in targets.values()), '/', len(targets))
    for key, counts in scores.items():
        print(key, dict(counts))
    return scores


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', nargs='?', type=Path, default=HERE)
    parser.add_argument('--groups', nargs='+', choices=FILES, default=list(FILES))
    args = parser.parse_args()
    check(len(set(args.groups)) == len(args.groups), 'Repeated group')
    audit(args.folder, args.groups)
