"""Challenge a five-position warning on clean clips with different x264 settings."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path

from test_tile_motion import measure, scenes
from test_residual import tail_scenes


def controls():
    shared = [*scenes('fresh'), *scenes('confirm'), *scenes('detail')]
    shared.extend((name, tail_scenes.scene(name, False)) for name in ('dials', 'slats'))
    for name, src in shared:
        for left, right in ((None, 35), (None, 41), (18, 34), (22, 38), (26, 40), (30, 42)):
            yield 'clean', name, src, left, right, False, 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('cli', 'ff', 'report'):
        p.add_argument(k, type=Path)
    args = p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh report path')
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda x: measure(args, x), controls()))
    totals = dict(clips=len(rows))
    for k in ('correct', 'wrong', 'eligible'):
        totals[k] = sum(r[k] for r in rows)
    totals['correct_flagged_at_five'] = sum(item['correct'] and item['span'] == 5
        for r in rows for item in r['alerts'])
    with args.report.open('x') as out:
        json.dump(dict(totals=totals, rows=rows), out, indent=2)
        out.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
