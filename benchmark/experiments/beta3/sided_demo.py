# SPDX-License-Identifier: LGPL-2.1-or-later
"""Recreate the changed pairs on News and Crew and check both VMAF input orders."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from runcheck import SAVED, bench, blends, check_fixed, ensure, joint, m, read
from tile_vmaf import check
from moving_controls import execute


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('build', 'cache', 'out'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    ensure(args.floor_gib >= 0, 'Invalid floor')
    floor = args.floor_gib * 2**30
    root = args.out.resolve()
    root.mkdir()
    changes, _ = check_fixed()
    data = read(SAVED)['cases']
    rows, _ = joint.baseline()
    tools = [(args.build/name).resolve(strict=True) for name in ('framealign', 'ffmpeg')]
    for title in ('news', 'crew'):
        key = title+'.weak_mix'
        folder = root/title
        folder.mkdir()
        m.room(folder, floor)
        source = bench.BY_ID[title]
        ensure(source['split'] == 'evaluation' and key in changes, 'Missing changed case')
        a = m.decode(m.source(source, args.cache, folder, True, floor), m.N, True)
        b, truth, ar, br, pts, _ = m.progressive(a, 'weak_mix')
        files = [folder/'a.mkv', folder/'b.mkv']
        m.encode(a, ar, files[0], 'identity')
        m.encode(b, br, files[1], 'weak_mix', pts)
        ref, = [r for r in rows if r['source'] == title and r['case'] == 'weak_mix']
        raw = [m.decode(f, m.N) for f in files]
        ensure(truth == ref['lineage'] and ref['decoded_sha256'] == [
            sha256(b''.join(deck)).hexdigest() for deck in raw], 'Changed fixture')
        trace, pairs = blends.unpack(ref, data[key])
        actual = execute(tools, files, raw, folder, truth)
        ensure([list(p) for p in actual['pairs']] == trace['pairs'], 'Changed pair map')
        print(title, 'additional exclusions', changes[key][0])
        check(folder, args.build.resolve(), files,
              dict(pairs=trace['pairs'], stats=blends.count(ref, pairs)))


if __name__ == '__main__':
    main()
