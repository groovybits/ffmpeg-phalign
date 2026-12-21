# SPDX-License-Identifier: LGPL-2.1-or-later
"""Force the known correspondence on otherwise identical, clean H.264 encodes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import cadence_cases
from cadence_verify import encode
from retained_verify import all_positions, HERE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('core', 'bridge'):
        parser.add_argument(field, type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode
    stats = Counter()
    flagged = []
    digest = cadence_cases.verify()
    with TemporaryDirectory() as build:
        root = Path(build)
        shutil.copy(HERE/'retained_all.rs', root)
        shutil.copy(args.core/'regional/retained.rs', root)
        subprocess.run(['rustc', '--edition=2021', '-O', 'retained_all.rs'], cwd=root, check=True)
        for spec, video, audio in cadence_cases.cases():
            if spec['case'] != 'splice':
                continue
            ids = spec['ids']
            clean = video[0][ids]
            assert len(set(ids)) == len(ids)
            controls = dict(spec, altered=[], gold=[(i,j) for j,i in enumerate(ids)])
            with TemporaryDirectory(dir=root) as tmp:
                folder = Path(tmp)
                left = decode(encode(folder, 'left', video[0], audio[0], spec['pts_ms'][0], spec['crf'][0]))
                for crf in range(23, 40, 2):
                    right = decode(encode(folder, str(crf), clean, audio[1], spec['pts_ms'][1], crf))
                    hits, counts = all_positions(root/'retained_all', folder, [left, right], controls, set())
                    assert len(hits) == counts['correct']
                    stats.update(cases=1, authored=len(ids), flagged=len(hits))
                    if hits:
                        flagged.append([spec['scene'], crf, sorted(hits)])
    assert stats['cases'] == 18
    print(json.dumps(dict(fixture=digest, totals=stats, flagged=flagged), indent=2, sort_keys=True))
    if flagged:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
