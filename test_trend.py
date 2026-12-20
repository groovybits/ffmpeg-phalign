"""Score isolated trajectory proposals against authored IDs without a seed map."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from quiet_scenes import CRFS
from test_local_patch import decode
from test_motion_windows import SUITES, gray
from test_paired_zoom import encode
from test_quiet_phase import stable
from test_quiet_timing import centers
from trend import trios


def propose(a, b):
    return trios(a, b, stable(a, b, centers(a, b)))


def run(root, suite):
    def planes(path, n):
        if suite == 'fresh':
            return decode(path, n)
        return {'32x32': gray(path).reshape(n, -1)}

    for scene, case, lhs, rhs, truth, ids in SUITES[suite]():
        ref = root/f'{suite}-{scene}-{case}.mkv'
        encode(ref, lhs)
        a = planes(ref, len(lhs))
        for crf in ((18, 27, 36) if scene == 'marker' else CRFS):
            dst = root/f'{suite}-{scene}-{case}-{crf}.mkv'
            encode(dst, rhs, crf)
            b = planes(dst, len(rhs))
            for size in a:
                hits = propose(a[size], b[size])
                assert hits == {(j, i) for i, j in propose(b[size], a[size])}
                errors = hits-truth
                yield dict(suite=suite, scene=scene, case=case, crf=crf, size=size,
                           eligible=len(truth), correct=len(hits & truth), wrong=len(errors),
                           blends=sum(ids[j] is None for i, j in errors),
                           proposals=sorted(hits), errors=sorted(errors))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new filename')
    rows = []
    totals = {}
    with TemporaryDirectory() as folder:
        for name in ('fresh', 'fixed', 'edits'):
            items = list(run(Path(folder), name))
            assert len(items) == {'fresh': 120, 'fixed': 96, 'edits': 54}[name]
            rows.extend(items)
            for size in sorted({r['size'] for r in items}):
                counts = {key: sum(r[key] for r in items if r['size'] == size)
                          for key in ('eligible', 'correct', 'wrong', 'blends')}
                totals[name+'_'+size] = counts
                print(name, size, counts, flush=True)
    files = ('trend.py', 'test_quiet_phase.py', 'test_quiet_timing.py', 'test_trend.py')
    hashes = {name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in files}
    with args.output.open('x') as f:
        json.dump(dict(sources_sha256=hashes, totals=totals, rows=rows), f, indent=2)
        f.write('\n')
