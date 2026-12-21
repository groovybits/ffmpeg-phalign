# SPDX-License-Identifier: LGPL-2.1-or-later
"""Find the first unmet evidence requirement on each modified first-pass pair."""
from collections import Counter
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import cadence_verify as cv
from initial_verify import fixtures, read_map


def measure(args, driver, group):
    from test_replays import decode
    digest, cases = fixtures(group)
    totals, by_kind = Counter(), {}
    for spec, video, sound in cases():
        if not spec['altered']:
            continue
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = zip('ab', video, sound, spec['pts_ms'], spec['crf'], strict=True)
            files = [cv.encode(root, *row) for row in rows]
            pts = spec['pts_ms']
            triples, extra, _ = read_map(args.base_cli, args.base_ff, files, pts, True, False)
            locks = sorted({p[:2] for p in triples} - extra)
            command = [' '.join(str(1000*t) for t in times) for times in pts]
            command += [f'{i} {j}' for i, j in locks]
            for name, file in zip('ab', files, strict=True):
                (root/(name+'.yuv')).write_bytes(b''.join(decode(file)))
            text = subprocess.check_output([driver], cwd=root, input='\n'.join(command)+'\n',
                                           text=True, timeout=30)
            for row, lock in zip(text.splitlines(), locks, strict=True):
                i, j, stage = row.split()
                assert (int(i), int(j)) == lock
                if int(j) not in spec['altered']:
                    assert stage != 'withheld'
                    continue
                key = str(spec['percent']) if group == 'fresh' else spec['case']
                totals[stage] += 1
                by_kind.setdefault(key, Counter())[stage] += 1
    return dict(fixture=digest, totals=totals, by_kind=by_kind)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('core', 'bridge', 'base_cli', 'base_ff'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Keep assertions enabled')
    sys.path.insert(0, str(args.bridge))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = (args.core/'regional/initial.rs').read_text()
        driver = Path(__file__).with_suffix('.rs').read_text()
        # Wrap the original module so its private routines remain private.
        (root/'initial.rs').write_text(source + '\n' + driver.replace('fn main()', 'pub fn run()'))
        (root/'probe.rs').write_text('mod initial; fn main() { initial::run(); }')
        subprocess.run(['rustc', '--edition=2021', '-O', 'probe.rs'], cwd=root, check=True)
        result = {key: measure(args, root/'probe', key) for key in ('cadence', 'fresh')}
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
