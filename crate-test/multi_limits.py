# SPDX-License-Identifier: LGPL-2.1-or-later
"""Attribute each changed coordinate to its earliest failure in the original review."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import cadence_verify as cv
from initial_verify import fixtures, read_map


def measure(args, driver, result):
    from test_replays import decode
    digest, cases = fixtures('fresh')
    assert result['fixture'] == digest and result['group'] == 'fresh'
    before, removed, kinds, by_dose = Counter(), Counter(), Counter(), Counter()
    for (spec, video, audio), case in zip(cases(), result['breakdown'], strict=True):
        assert (spec['scene'], spec['case']) == (case['scene'], case['case'])
        changes = set(map(tuple, case['removed']['assisted']))
        assert all(set(map(tuple, rows)) == changes for rows in case['removed'].values())
        if not spec['altered']:
            assert not changes
            continue
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pts = spec['pts_ms']
            paths = [cv.encode(root, *row) for row in
                     zip('ab', video, audio, pts, spec['crf'], strict=True)]
            triples, extra, data = read_map(args.base_cli, args.base_ff, paths, pts, True, False)
            prior = set(map(tuple, data['regional']['initial_withheld']))
            locked = {r[:2] for r in triples} - extra
            assert changes <= locked
            coords = sorted(locked | prior)
            for name, file in zip('ab', paths, strict=True):
                (root/(name+'.yuv')).write_bytes(b''.join(decode(file)))
            lines = [' '.join(str(t*1000) for t in times) for times in pts]
            lines += [f'{i} {j}' for i, j in coords]
            out = subprocess.check_output([driver], input='\n'.join(lines)+'\n',
                                          cwd=root, text=True, timeout=60)
            for row, pair in zip(out.splitlines(), coords, strict=True):
                a, b, stage = row.split()
                assert pair == (int(a), int(b))
                assert (pair in prior) == (stage == 'withheld')
                j = pair[1]
                if pair in locked and j in spec['altered']:
                    before[stage] += 1
                if pair in changes:
                    assert j in spec['altered']
                    removed[stage] += 1
                    by_dose[str(spec['percent'])] += 1
                    if stage == 'clock_or_edge':
                        assert min(pair) >= 4 and all(i+4 < len(t) for i, t in zip(pair, pts))
                        kinds['retained' if j in spec['retained'] else 'skipped'] += 1
    assert before == dict(no_usable_region=312, clock_or_edge=237,
                          center_evidence=94, sequence_or_locks=1)
    assert sum(removed.values()) == result['scores']['assisted']['removed']['modified']
    return dict(before=before, removed=removed, left=before-removed,
                clock_donor=kinds, dose_removed=by_dose)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('core', 'bridge', 'base_cli', 'base_ff', 'fresh'):
        parser.add_argument(name, type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.bridge))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        code = (args.core/'regional/initial.rs').read_text()
        probe = Path(__file__).with_name('initial_limits.rs').read_text()
        (root/'initial.rs').write_text(code + '\n' + probe.replace('fn main()', 'pub fn run()'))
        (root/'probe.rs').write_text('mod initial; fn main() { initial::run(); }')
        subprocess.run(['rustc', '--edition=2021', '-O', 'probe.rs'], cwd=root, check=True)
        result = measure(args, root/'probe', json.loads(args.fresh.read_text()))
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
