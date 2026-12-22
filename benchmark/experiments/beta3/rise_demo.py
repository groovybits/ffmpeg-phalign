# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generate the News example and check both VMAF input orders against v48."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from news_neighbors import bench, ensure, lines, m, sample
from tile_vmaf import check


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('build', 'cache', 'out'):
        p.add_argument('--'+key, type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    root = args.out.resolve()
    root.mkdir()
    floor = args.floor_gib * 2**30
    ensure(floor >= 0, 'Invalid floor')
    m.room(root, floor)
    source = bench.BY_ID['news']
    ensure(source['split'] == 'evaluation', 'Source has changed')
    ref = m.decode(m.source(source, args.cache, root, True, floor), m.N, True)
    tools = [(args.build/title).resolve(strict=True) for title in ('framealign', 'ffmpeg')]
    row = sample(root, ref, (0, 'forward', 3), tools)
    expected, = [r for r in lines(HERE/'news-v48.jsonl')
                 if (r['start'], r['trial'], r['bframes']) == (0, 'forward', 3)]
    ensure(row['decoded'] == expected['decoded'] and row['edited'] == expected['edited'],
           'Different delivery')
    result = row['result']
    for key in ('pairs', 'removed'):
        ensure([list(pair) for pair in result[key]] == expected['result'][key], 'Unexpected map')
    check(root, args.build.resolve(), [root/'a.mkv', root/'b.mkv'], expected['result'])


if __name__ == '__main__':
    main()
