"""Check downstream PSNR inputs and compare native PHAlign on actual x264 files."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from test_tail_context import cases, decode, edit, encode, N, score, write, Y


def render(ff, path, ref, candidate, mode):
    metrics = ('[r]split[r1][r2];[c]split[c1][c2];'
               '[c1][r1]psnr=stats_file=p.txt[ps];[c2][r2]ssim=stats_file=s.txt[ss]')
    log = subprocess.run([ff, '-nostdin', '-xerror', '-nostats', '-hide_banner',
                          '-threads', '1', '-i', ref, '-threads', '1', '-i', candidate,
                          '-filter_complex', '[0:v][1:v]'+mode+'[r][c];'+metrics,
                          '-map', '[ps]', '-map', '[ss]', '-f', 'null', '-'],
                         cwd=path, check=True, capture_output=True, timeout=60).stderr
    pairs = re.findall(rb'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                       rb'reference_pts=(-?\d+) candidate_pts=(-?\d+)', log)
    psnr, ssim = [(path/name).read_text().splitlines() for name in ('p.txt', 's.txt')]
    assert len(pairs) == len(psnr) == len(ssim)
    left, right = decode(ref), decode(candidate)
    found = []
    for n, row in enumerate(pairs):
        k, i, j, d, a, b = map(int, row)
        assert n == k and 0 <= d <= 64
        assert a == round(i*1000/30) and b == round(j*1000/30)
        assert 0 <= i < N and 0 <= j < N
        assert not found or (found[-1][0] < i and found[-1][1] < j)
        assert psnr[n].startswith(f'n:{n+1} ') and ssim[n].startswith(f'n:{n+1} ')
        # Compute MSE independently for every component in the logged pair.
        sq = (left[i].astype(float)-right[j])**2
        for plane, values in [('y', sq[:Y]), ('u', sq[Y:Y+Y//4]), ('v', sq[Y+Y//4:])]:
            mse = float(re.search('mse_'+plane+r':([0-9.]+)', psnr[n])[1])
            assert abs(mse - values.mean()) < .00501
        found.append((i, j))
    return set(found)


def measure(ff):
    for group, name, source, percent, crf in cases():
        edited, altered = edit(source, percent)
        for force in (False, True):
            for key, raw in [('CC', source), ('MM', edited)]:
                with TemporaryDirectory() as tmp:
                    folder = Path(tmp).resolve()
                    ref, candidate = folder/'ref.mkv', folder/'test.mkv'
                    encode(ref, source)
                    write(candidate, raw, crf, force)
                    excluded = altered if key == 'MM' else set()
                    truth = {(k,k) for k in range(N) if k not in excluded}
                    stats, accepted = {}, {}
                    for method, mode in [('rust', 'framealign=relock=1:texture=1:blend_guard=1:context=1'),
                                         ('native', 'phalign=window=8:distance=10:sadd=1')]:
                        forward = render(ff, folder, ref, candidate, mode)
                        reverse = {(j,i) for i,j in render(ff, folder, candidate, ref, mode)}
                        accepted[method] = forward
                        stats[method] = dict(forward=score(forward, truth, excluded),
                                             reverse=score(reverse, truth, excluded),
                                             different=len(forward ^ reverse))
                    assert not stats['rust']['different']
                    for method, other in [('rust', 'native'), ('native', 'rust')]:
                        delta = accepted[method]-accepted[other]
                        stats[method]['only_correct'] = len(delta & truth)
                        stats[method]['only_wrong'] = len(delta - truth)
                    yield dict(group=group, scene=name, percent=percent, crf=crf, force=force, key=key,
                               **stats)


def main():
    if not __debug__:
        raise SystemExit('Assertions must be enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ffmpeg', type=Path)
    parser.add_argument('control', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output filename')
    control = json.loads(args.control.read_text())['rows']
    rows = list(measure(args.ffmpeg.resolve(strict=True)))
    assert len(rows) == len(control)*2 == 44
    for row, case in zip(rows, (x for x in control for _ in range(2)), strict=True):
        assert all(row[k] == case[k] for k in ('group', 'scene', 'percent', 'crf', 'force'))
        assert json.loads(json.dumps(row['rust']['forward'])) == case['streams'][row['key']]
    totals = {}
    for mode in ('rust', 'native'):
        for order in ('forward', 'reverse'):
            for group in ('fixed', 'new'):
                subset = [r[mode][order] for r in rows if r['group'] == group]
                totals['-'.join((group, mode, order))] = {
                    k:sum(r[k] for r in subset)
                    for k in ('eligible', 'correct', 'missed', 'accepted', 'wrong', 'wrong_on_blends')}
    for group in ('fixed', 'new'):
        for method in ('rust', 'native'):
            totals[group+'-'+method+'-only'] = {
                label:sum(r[method][label] for r in rows if r['group']==group)
                for label in ('only_correct', 'only_wrong')}
    totals['native_asymmetric_files'] = sum(r['native']['different'] > 0 for r in rows)
    with args.output.open('x') as out:
        json.dump(totals, out, indent=2)
        out.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
