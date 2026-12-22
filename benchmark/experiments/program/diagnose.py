# SPDX-License-Identifier: LGPL-2.1-or-later
"""Optional diagnostic CLI. Check each final map before assigning first-stop reasons."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from challenge import test, ensure, room
import compare


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build', nargs=2, type=Path, required=True, metavar=('TRACE_CLI','FFMPEG'))
    ap.add_argument('--cache', type=Path, required=True)
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    cli, ff = [p.resolve(strict=True) for p in args.build]
    floor = args.floor_gib * 2**30
    reasons = Counter()
    rows = []
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        srcs = {k:test.m.source(test.bench.BY_ID[k], args.cache, root, True, floor).resolve()
                for k in test.STARTS}
        for file, starts in [('candidate.json', test.STARTS), ('candidate-fresh.json', test.FRESH)]:
            expected = Path(__file__).resolve().parent/'v36'/file
            for row in json.loads(expected.read_text())['cases']:
                spec = row['name'].split('.')
                if not row['eligible'] or spec[-1] != 'different':
                    continue
                room(root, floor)
                with TemporaryDirectory(dir=root) as td:
                    paths, streams, gold, _ = test.assemble(Path(td), srcs, spec, starts)
                    ensure(row['streams'] == [r['sha256'] for r in streams], 'Changed streams')
                    proc = compare._invoke([cli, *compare.FLAGS, '--regional-recovery', *paths],
                                           env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
                pairs = [p[:2] for p in json.loads(proc.stdout)['pairs']]
                ensure(pairs == row['pairs'], 'Diagnostic changed the final map')
                lines = re.findall(r'^TRACE (\d+) (\d+) (.+)$', proc.stderr.decode(), re.M)
                decisions = {(int(i), int(j)):why.split()[0] for i,j,why in lines}
                ensure(len(lines) == len(gold) and set(decisions) == gold, 'Missing proposals')
                misses = [[i,j,decisions[i,j]] for i,j in sorted(gold-set(map(tuple,pairs)))]
                reasons.update(why for _,_,why in misses)
                rows.append(dict(file=file, name=row['name'], misses=misses))
    print(dict(reasons))
    test.bench.put(args.out, dict(cases=rows, reasons=dict(reasons)))


if __name__ == '__main__':
    main()
