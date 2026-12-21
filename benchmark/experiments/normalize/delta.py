# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare two complete Benchmark 1.0 regional runs, without pooling input orders."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
from media import ensure

SPLITS = [('core', 'development', 'dev'), ('crowd', 'development', 'cdev'),
          ('core', 'evaluation', 'core'), ('crowd', 'evaluation', 'crowd')]
MEASURES = ('eligible', 'correct', 'accepted', 'mixed_accepted', 'repeated_on_time',
            'foreign_accepted', 'wrong_time', 'ambiguous')


def read(path):
    return json.loads(path.read_text())


def compare(prior, candidate):
    counts = {split: Counter() for split in ['development', 'evaluation']}
    changes = []
    profiles = {}
    for track, split, folder in SPLITS:
        expected = [r['id']+'.'+c for r in bench.SOURCES for c in bench.recipes(r)
                    if r['track'] == track and r['split'] == split]
        old, new = [read(p/folder/'run.json') for p in (prior, candidate)]
        ensure(old['expected'] == new['expected'] == expected, 'Wrong case list')
        for key, value in [('prior', old), ('candidate', new)]:
            hashes = [r['sha256'] for r in value['matchers']['regional']]
            ensure(hashes == profiles.setdefault(key, hashes), 'Mixed builds')
        for name in expected:
            a, b = [read(p/folder/(name+'.json')) for p in (prior, candidate)]
            for k in ['case', 'source', 'track', 'split', 'lineage', 'pts_ms', 'rate',
                      'boundary', 'decoded_sha256']:
                ensure(a[k] == b[k], name+' changed '+k)
            ensure(name == b['source']+'.'+b['case'] and (track, split) == (b['track'], b['split']),
                   'Mismatched label')
            maps, stats = [], []
            for row in (a,b):
                forward, reverse = [row['maps'][d]['regional'] for d in ('forward', 'reverse')]
                ensure(forward == reverse, name+' reversed order changed')
                results = row['scores']['forward']['regional']
                ensure(results == row['scores']['reverse']['regional'], name+' reversed counts changed')
                pairs = set(map(tuple, forward))
                ensure(len(pairs) == results['accepted'] == len(forward), 'Duplicate or missing pairs')
                maps.append(pairs)
                stats.append(results)
            before, after = maps
            x, y = stats
            # The gate is stricter than unchanged totals. Preserve every old
            # coordinate, then require the strict-correct gain to equal ALL
            # additions. No removal of one error can mask a new error.
            ensure(before <= after, name+' removed a previous coordinate')
            ensure(x['eligible'] == y['eligible'] and y['correct']-x['correct'] == len(after-before),
                   name+' added a nonunique or incorrect coordinate')
            ensure(all(b['lineage'][j] == [i] for i,j in after-before), name+' added non-original')
            totals = counts[split]
            totals.update({k:y[k] for k in MEASURES})
            totals.update(cases=1, prior_correct=x['correct'], prior_accepted=x['accepted'],
                          gained=len(after-before), lost=0, new_other=0,
                          targets=int(y['eligible'] > 0),
                          empty=int(y['eligible'] > 0 and not after),
                          perfect=int(y['eligible'] > 0 and y['eligible']==y['correct']==len(after)))
            if after != before:
                changes.append(dict(name=name, split=split, prior=x['correct'], current=y['correct'],
                                    eligible=y['eligible'], additions=sorted(after-before)))
    return dict(totals=counts, changed=changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prior', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    result = compare(args.prior, args.candidate)
    print(json.dumps(result['totals'], indent=2))
    bench.put(args.out, result)
