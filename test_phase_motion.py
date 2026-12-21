"""Independent motion fixtures for the half-rate five-position diagnostic."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from test_neighbor_phase import report, videos


def cases():
    y, x = np.indices((144, 256))
    rng = np.random.default_rng(43061)
    for scene in ('zoom', 'orbit', 'ripples'):
        bg = rng.integers(45, 200, (120, 180))
        frames = []
        for k in range(80):
            if scene == 'zoom':
                z = 1 + k*.007
                yy, xx = (y-72)/z+120, (x-128)/z+180
            elif scene == 'orbit':
                yy, xx = y+33*np.sin(.107*k)+45, x+40*np.cos(.107*k)+46
            else:
                yy = y+26+14*np.sin(x/16+.09*k)
                xx = x+34+22*np.cos(y/31-.071*k)
            lum = bg[(yy//2).astype(int), (xx//2).astype(int)]
            cb = 116+lum[::2, ::2]//6
            cr = 141-lum[::2, ::2]//7
            frames.append(np.concatenate((lum.ravel(), cb.ravel(), cr.ravel())))
        a = np.array(frames, dtype='u1')
        lineage = Counter(map(bytes, a))
        repeated = {i for i, f in enumerate(a) if lineage[bytes(f)] > 1}
        assert repeated == ({70, 71, 72, 73} if scene == 'zoom' else set())
        for q in (25, 36):
            for phase, label in enumerate(('even', 'odd')):
                path = list(range(phase, 80, 2))
                for changed in (False, True):
                    b = a[path]
                    right = path.copy()
                    if changed:
                        for j in [8, *range(14, 24)]:
                            neighbor = a[path[j]+(1 if phase else -1)]
                            b[j] = (95*b[j].astype(int)+5*neighbor.astype(int)+50)//100
                            right[j] = None
                    for j, source in enumerate(right):
                        if source is None:
                            assert bytes(b[j]) not in lineage
                        else:
                            assert bytes(b[j]) == bytes(a[source])
                    yield (scene, label+('_mix' if changed else ''), q, a, b,
                           list(range(80)), right)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe'):
        parser.add_argument(key, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable Python assertions')
    rows = list(report(args.probe, videos(args, cases())))
    assert len(rows) == 24
    for lane in ('pairs', 'hints'):
        counts = Counter()
        for row in rows:
            for i, j, *_ in row[lane]:
                target = row['right'][j]
                if target is None:
                    category = 'modified'
                elif row['scene'] == 'zoom' and target in (70, 71, 72, 73):
                    category = 'ambiguous'
                else:
                    category = 'correct' if i == target else 'wrong'
                counts[category] += 1
                if [i, j] in row['alerts'][lane]:
                    counts[category+'_warned'] += 1
        print(lane, dict(counts))
