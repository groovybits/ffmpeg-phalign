# SPDX-License-Identifier: LGPL-2.1-or-later
"""Offline, bounded, picture-only checks on new hypotheses from measured maps."""
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
budget = runpy.run_path(str(HERE / 'hole-budget.py'))
from replay import bench, m, ensure, fields  # noqa: E402

FLOOR = 16 * 2**30


def review(path, ref, other, source, row, points, phase, job):
    case = row['case']
    export = job/'export'
    # Use the benchmark's existing generator, without re-running alignment.
    bench.run_case(source, case, ref, other, path, job, {}, export)
    metadata = json.loads((export/'truth.json').read_bytes())
    for key in ('source', 'case', 'decoded_sha256', 'pts_ms', 'lineage', 'rate'):
        ensure(metadata[key] == row[key], 'Changed fixture ' + key)
    files = []
    for side in ['a', 'b']:
        raw = job/(side+'.rgba')
        m.ff('-i', export/(side+'.mkv'), '-map', '0:v:0', '-an', '-fps_mode', 'passthrough',
             '-threads:v', '1', '-pix_fmt', 'rgba', '-f', 'rawvideo', raw)
        files.append(raw)
    request = dict(anchors=points, phase=sorted(phase),
                   pts=[[1000*t for t in ts] for ts in row['pts_ms']])
    result = subprocess.run(['node', HERE/'hole-review.cjs', *files], input=json.dumps(request),
                            text=True, stdout=subprocess.PIPE, check=True, timeout=90)
    return json.loads(result.stdout)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('driver', type=Path)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--scratch', type=Path, required=True)
    p.add_argument('--case', help='one case with timing proposals')
    p.add_argument('--verify', type=Path, help='compare final counts with the saved table')
    args = p.parse_args()
    jobs = defaultdict(list)
    records = {}
    summary = defaultdict(Counter)
    for name, row, trace, accepted, offers in budget['inventory'](args.driver):
        ensure(row['split'] in ('evaluation', 'development'), 'Unexpected split')
        if offers['phase'] and args.case in (None,name):
            jobs[row['source']].append((name, row, trace['pairs'], accepted, offers['phase']))
    for ident, cases in jobs.items():
        m.room(args.scratch, FLOOR)
        source = bench.BY_ID[ident]
        ensure(source['split'] == cases[0][1]['split'], 'Different source split')
        with TemporaryDirectory(dir=args.scratch) as directory:
            root = Path(directory)
            path = m.source(source, args.cache, root, True, FLOOR)
            kind = source['kind']
            ref = m.decode(path, m.N, True) if kind=='progressive' else fields.native(path, kind, root)
            other = None
            if any(item[1]['case']=='ad_insert' for item in cases):
                alt = bench.BY_ID[source['other']]
                ensure(alt['split']==source['split'] and alt['track']==source['track'], 'Different split')
                other = m.decode(m.source(alt, args.cache, root, True, FLOOR), m.N, True)
            for name, row, anchors, accepted, phase in cases:
                m.room(root, FLOOR)
                with TemporaryDirectory(dir=root) as job:
                    decisions = review(path, ref, other, source, row, anchors, phase, Path(job))
                good = budget['fc'].validate_truth(row)
                previous = phase
                counts = Counter(cases=1, phase=len(phase))
                for kind in ('local', 'wider', 'temporal'):
                    coords = set(map(tuple, decisions[kind]))
                    ensure(len(coords)==len(decisions[kind]) and coords<=previous, 'Invalid subset')
                    ensure(not (coords & accepted), 'Already accepted')
                    budget['fc'].checked_pairs(row, sorted(accepted | coords))
                    counts[kind] = len(coords & good)
                    counts[kind+'_wrong'] = len(coords-good)
                    previous = coords
                for category in ('all', budget['fc'].category(row['case'])):
                    summary[row['split']+'/'+category].update(counts)
                records[name] = decisions
                print(name, len(phase), len(previous), file=sys.stderr, flush=True)
    ensure(len(records)==(1 if args.case else 92), 'Unexpected case count')
    result = dict(cases=records, totals=dict(summary))
    if args.verify:
        table = json.loads(args.verify.read_bytes())
        ensure(args.case or set(table)==set(records), 'Different cases')
        for name, values in records.items():
            ensure(len(values['temporal'])==table[name], 'Review changed for '+name)
        print('Verified picture checks in both orders:', len(records))
    else:
        print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
