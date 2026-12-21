# SPDX-License-Identifier: LGPL-2.1-or-later
"""Differential check of the 3:2 cadence veto and its independent full-path diagnostic."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import cadence_cases
import cadence_verify as cv
import retained_blind
import retained_confirm
import retained_mixed
import skipped_probe
from regional_verify import comparison, check_graph

HERE = Path(__file__).resolve().parent


def all_positions(driver, root, raw, spec, queries):
    # These labels are for the standalone diagnostic only. They never go
    # into either actual matcher. Include unexpected positions in the map.
    authored = {(i, j) for j, i in enumerate(spec['ids'])}
    lines = [' '.join(str(t*1000) for t in row) for row in spec['pts_ms']]
    for name, data in zip('ab', raw, strict=True):
        (root/(name+'.yuv')).write_bytes(b''.join(data))
    request = lines + [f'{i} {j}' for i, j in sorted(authored | queries)]
    p = subprocess.run([driver], input='\n'.join(request), text=True, cwd=root, check=True,
                       stdout=subprocess.PIPE, timeout=30)
    flags = {tuple(map(int, row.split())) for row in p.stdout.splitlines()}
    assert flags <= authored | queries
    return flags, cv.classify(flags & authored, spec)


def trial(args, folder, spec, video, audio):
    from test_replays import decode
    raw, paths = [], []
    pts = spec['pts_ms']
    for row in zip('ab', video, audio, pts, spec['crf'], strict=True):
        paths.append(cv.encode(folder, *row))
        raw.append(decode(paths[-1]))
    assert list(map(len, raw)) == list(map(len, video))
    modes = {}
    for mode in cv.MODES:
        sound, clock = mode == 'assisted', mode == 'clock'
        for step in (1, -1):
            maps, additions = [], []
            for cli, ff in ((args.base_cli, args.base_ff), (args.cli, args.ff)):
                os.environ['FRAMEALIGN_FFMPEG'] = str(ff)
                data = comparison(cli, paths[::step], sound, clock)
                triples = cv.pairs(data, pts[::step])
                extra = set(map(tuple, data['regional']['added']))
                assert len(extra) == len(data['regional']['added'])
                assert extra <= {r[:2] for r in triples}
                maps.append(triples)
                additions.append(extra)
            old, new = maps
            earlier, current = additions
            assert new <= old and current <= earlier, 'unexpected pair or changed distance'
            assert {r[:2] for r in old-new} == earlier-current, 'first pass changed'
            check_graph(args.ff, paths[::step], raw[::step], data, sound, folder, clock=clock)
            if step == 1:
                forward = maps, additions
            else:
                assert [{(j, i, d) for i, j, d in m} for m in maps] == forward[0]
                assert [{(j, i) for i, j in m} for m in additions] == forward[1]
        modes[mode] = ([{r[:2] for r in m} for m in forward[0]], forward[1])
    queries = set.union(*(set(pair[0]) for _, pair in modes.values()))
    flags, forced = all_positions(args.driver, folder, raw, spec, queries)
    scores = {}
    for mode, ((old, new), (earlier, current)) in modes.items():
        assert earlier - current == earlier & flags, 'standalone diagnostic disagrees'
        scores[mode] = dict(prior=cv.classify(old, spec), candidate=cv.classify(new, spec),
                            removed=cv.classify(old-new, spec), recovery=cv.classify(current, spec))
    return scores, modes['assisted'], forced, sorted(flags & set(spec['gold']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('core', 'bridge', 'base_cli', 'base_ff', 'cli', 'ff'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    sources = dict(cadence=cadence_cases.cases, chips=skipped_probe.new_inputs,
                   blind=retained_blind.cases, confirm=retained_confirm.cases, mixed=retained_mixed.cases)
    parser.add_argument('--group', choices=sources, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    sys.path.insert(0, str(args.bridge))
    group = args.group
    if group == 'chips':
        from hashlib import sha256
        digest = sha256()
        for spec, video, audio in sources[group]():
            digest.update(json.dumps(spec, sort_keys=True).encode())
            for arr in (*video, *audio):
                digest.update(arr.tobytes())
        lock = digest.hexdigest()
        assert lock == json.loads((HERE/'skipped-results.json').read_text())['fresh_sha256']
    else:
        lock = dict(cadence=cadence_cases, blind=retained_blind, confirm=retained_confirm, mixed=retained_mixed)[group].verify()
    total = {mode: {} for mode in cv.MODES}
    result = dict(group=group, fixture=lock, scores=total, forced=Counter(), eligible=0, authored=0,
                  cases=0, changes=[], restorations=Counter(), lost_controls=[])
    with TemporaryDirectory() as build:
        root = Path(build)
        args.driver = root/'retained_all'
        shutil.copy(HERE/'retained_all.rs', root)
        shutil.copy(args.core/'regional/retained.rs', root)
        subprocess.run(['rustc', '--edition=2021', '-O', 'retained_all.rs'], cwd=root, check=True)
        def run(spec, video, audio):
            with TemporaryDirectory(dir=root) as tmp:
                return trial(args, Path(tmp), spec, video, audio)
        for spec, video, audio in sources[group]():
            scores, ((old, new), (extra, after)), forced, losses = run(spec, video, audio)
            result['cases'] += 1
            result['eligible'] += len(spec['gold'])
            result['authored'] += len(spec['ids'])
            result['forced'].update(forced)
            if losses:
                result['lost_controls'].append([spec['scene'], spec['case'], losses])
            for mode, fields in scores.items():
                for name, counts in fields.items():
                    total[mode].setdefault(name, Counter()).update(counts)
            if extra-after:
                result['changes'].append([spec['scene'], spec['case'], sorted(extra-after)])
            if group == 'cadence':
                for i, j in sorted(extra):
                    if j not in spec['altered']:
                        continue
                    clean = video[1].copy()
                    assert spec['ids'][j] == i and spec['ids'].count(i) == 1
                    clean[j] = video[0][i]
                    assert np.flatnonzero(np.any(clean != video[1], axis=1)).tolist() == [j]
                    twin = dict(spec, gold=spec['gold']+[(i,j)], altered=[k for k in spec['altered'] if k != j])
                    report, ((before, now), _), _, bad = run(twin, (video[0], clean), audio)
                    assert (i,j) in before
                    lost = sum(r['removed']['correct'] for r in report.values())
                    result['restorations'].update(cases=1, retained=int((i,j) in now),
                                                  lost_across_modes=lost, forced_lost=len(bad))
            print(group, result['cases'], file=sys.stderr, flush=True)
    assert result['cases'] == dict(cadence=16, chips=20, blind=12, confirm=20, mixed=28)[group]
    result['graphs'] = (result['cases']+result['restorations']['cases'])*2*len(cv.MODES)
    if group == 'cadence':
        assert result['restorations']['cases'] == 21
    print(json.dumps(result, indent=2, sort_keys=True))
    if (result['lost_controls'] or any(r['removed']['correct'] for r in total.values()) or
            result['restorations']['forced_lost'] or result['restorations']['lost_across_modes']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
