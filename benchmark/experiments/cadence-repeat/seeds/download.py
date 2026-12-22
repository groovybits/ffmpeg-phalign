# SPDX-License-Identifier: LGPL-2.1-or-later
"""Acquire just the two non-reserve CIF files, checked against the manifest."""
import argparse
from pathlib import Path

import bench
import media


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    cache = parser.parse_args().cache.resolve()
    cache.mkdir(exist_ok=True)
    for name in ('akiyo', 'crew'):
        row = bench.BY_ID[name]
        media.ensure(row['track'] == 'core' and row['split'] != 'reserve'
                     and row['file'] == name + '_cif.y4m' and row['bytes'] < 48_000_000
                     and row['url'] == 'https://media.xiph.org/video/derf/y4m/' + row['file'],
                     'Unexpected public source')
        print(media.source(row, cache, cache, False, 13 * 2**30))
