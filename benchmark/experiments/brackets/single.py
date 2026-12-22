# SPDX-License-Identifier: LGPL-2.1-or-later
"""Isolate one weak blend and test exactly which decoded samples changed."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from run import HERE, test, changed, decode, ensure, room


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ffmpeg', required=True, type=Path)
    ap.add_argument('--cache', required=True, type=Path)
    ap.add_argument('--floor-gib', type=int, default=16)
    ap.add_argument('--out', required=True, type=Path)
    args = ap.parse_args()
    ensure(args.floor_gib >= 0 and not args.out.exists(), 'Check reserve and output')
    floor = args.floor_gib*2**30
    name = 'same.akiyo.akiyo.different'
    control = next(r for r in json.loads((HERE.parent/'program/v36/candidate.json').read_text())['cases']
                   if r['name'] == name)
    with TemporaryDirectory() as td:
        tmp = Path(td).resolve()
        room(tmp, floor)
        src = test.m.source(test.bench.BY_ID['akiyo'], args.cache, tmp, True, floor).resolve()
        paths, meta, _, _ = test.assemble(tmp, {'akiyo':src}, name.split('.'))
        ensure([m['sha256'] for m in meta] == control['streams'], 'Control changed')
        variant = tmp/'single'
        variant.mkdir()
        alt, am = changed(variant, src, test.STARTS['akiyo'], 'akiyo', 'same', [(13,13)], 1)
        a, b = [test.pictures(path)[1] for path in (tmp/'stamped1.y4m',variant/'variant.y4m')]
        delta = [sum(u!=v for u,v in zip(x,y,strict=True)) for x,y in zip(a,b,strict=True)]
        ensure([i for i,n in enumerate(delta) if n] == [13], 'Wrong single edit')
        x, y = [decode(args.ffmpeg.resolve(strict=True), p, 43) for p in (paths[1],alt)]
        results = dict(input_changed_samples=delta[13], before=meta[1]['sha256'], after=am['sha256'],
                       same_stream=paths[1].read_bytes()==alt.read_bytes(),
                       output_changed_samples=(x!=y).sum(axis=(1,2)).tolist())
        print(results)
        test.bench.put(args.out, results)


if __name__ == '__main__':
    main()
