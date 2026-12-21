# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit the 37 historical misses by exact position, including repeated uses of a source."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import beta_cases
from beta_eval import encode
from regional_pressure import measure
from regional_verify import check_graph


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bridge', 'base_cli', 'base_ff', 'candidate_cli', 'candidate_ff'):
        parser.add_argument(name, type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode

    beta_cases.verify()
    builds = dict(baseline=(args.base_cli, args.base_ff),
                  candidate=(args.candidate_cli, args.candidate_ff))
    target = json.loads(Path(__file__).with_suffix('.json').read_text())
    rows = {}
    hits, indices, total = [], set(), 0
    for spec, video, audio in beta_cases.cases():
        if spec['scene'] != 'beacon':
            continue
        name = spec['case']
        expected = set(map(tuple, target.get(name, [])))
        assert expected <= beta_cases.eligible(spec)
        total += len(expected)
        indices.update(i for i, _ in expected)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = zip('ab', video, audio, spec['crf'], spec['fps'], strict=True)
            paths = [encode(root, *args) for args in inputs]
            raw = [decode(p) for p in paths]
            pts = [[round(i * 1000 / fps) * 1000 for i in range(len(frames))]
                   for frames, fps in zip(video, spec['fps'], strict=True)]
            reports, maps = measure(builds, paths, pts, 'assisted')
            for (label, step), report in reports.items():
                check_graph(builds[label][1], paths[::step], raw[::step], report, True, root)
            old = {(i, j) for i, j, _ in reports['baseline', 1]['pairs']}
            assert not old & expected, (name, 'baseline already includes a target', old & expected)
            gained = maps['gained']
            assert gained <= beta_cases.eligible(spec), (name, gained - beta_cases.eligible(spec))
            hits.extend(i for i, _ in gained & expected)
            rows[name] = dict(recovered=sorted(gained & expected), withheld=sorted(expected - gained),
                              other_correct=sorted(gained - expected))
    assert len(rows) == 12 and total == 37 and target.keys() <= rows.keys()
    print(json.dumps(dict(targets=total, recovered=len(hits), source_indices=len(indices),
                          recovered_indices=len(set(hits)), graph_checks=len(rows) * 4, cases=rows),
                     indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
