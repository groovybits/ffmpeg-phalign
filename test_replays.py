"""Compare identical coded inputs with and without the shared replay screen."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import numpy as np

from scene_inputs import cases, W, H
from test_scene_overview import encode, run, FLAGS

SIZE = W*H*3//2


def moving(seed, count=80):
    """New textured moving panels. The source lineage is fixed before encoding."""
    rng = np.random.default_rng(seed)
    y, x = np.indices((H, W))
    panel = rng.integers(35, 196, size=(H//8, W//8))
    result = []
    for t in range(count):
        a = panel[(y + 2*t)//8 % (H//8), (x + 5*t)//8 % (W//8)]
        band = abs((x-3*t+y//3) % 221-96) < 11
        lum = np.where(band, 218, a + (x+y+3*t) % 9)
        cb = np.where(band, 74, 134+a//9)[::2, ::2]
        cr = np.where(band, 192, 123-a//7)[::2, ::2]
        result.append(np.concatenate([k.ravel() for k in (lum, cb, cr)]))
    return np.asarray(result, dtype='u1')


def carousel():
    """A different motion family reserved until after selecting the thresholds."""
    y, x = np.indices((H, W))
    result = []
    for t in range(80):
        dx = x-111-20*np.cos(t/11)
        dy = y-68-12*np.sin(t/8)
        r = np.hypot(dx, dy)
        spokes = np.sin(9*np.arctan2(dy, dx) + t*.64 + .09*r) > 0
        disk = r < 61
        luma = np.where(disk, 54+spokes*125, 76+((x+y)//12 % 2)*34)
        cb = np.where(disk & spokes, 157, 83)[::2, ::2]
        cr = np.where(disk & spokes, 79, 154)[::2, ::2]
        result.append(np.concatenate([k.ravel() for k in (luma, cb, cr)]))
    assert len(set(map(bytes, result))) == 80
    return np.asarray(result, dtype='u1')


def inputs():
    for c in cases():
        yield 'fixed', c['name'], c['left'], c['right'], c['left_ids'], c['right_ids']
    for seed in (71, 318):
        x = moving(seed)
        ids = list(range(len(x)))
        for name, path in [('intact', ids), ('skip', ids[:40]+ids[43:]),
                           ('replay', ids[:53]+ids[12:28]+ids[53:]),
                           ('short_replay', ids[:48]+ids[9:15]+ids[48:]),
                           ('hold', ids[:32]+[31]*4+ids[32:])]:
            yield 'fresh', f'{seed}_{name}', x, x[path], ids, path
        yield 'fresh', f'{seed}_disjoint', x[::2], x[1::2], ids[::2], ids[1::2]
        # The insert comes from a separate scene.
        alt = moving(seed+1)
        y = np.vstack([x[:44], alt[4:23], x[44:]])
        yield 'fresh', f'{seed}_insert', x, y, ids, ids[:44]+list(range(80,99))+ids[44:]
    # Same set and camera move, different foreground action. Both takes
    # occur on both sides. Removing either would lose unique pairs.
    for seed in (514, 832):
        a = moving(seed)
        ids = list(range(80))
        take = a[12:28].copy()
        for k in range(len(take)):
            panel = take[k, :W*H].reshape(H, W)
            panel[40:74, 10+9*k:50+9*k] = 222
        src = np.vstack([a[:53], take, a[53:]])
        order = ids[:53]+list(range(80, 96))+ids[53:]
        yield 'lookalike', f'{seed}_second_take', src, src.copy(), order, order
    sample = next(c for c in cases() if c['name'] == 'repeated_break')
    # Increase the distance between the two passes beyond the local search.
    spacer = moving(923, 124)
    left = np.vstack([sample['left'][:76], spacer, sample['left'][106:]])
    labels = sample['left_ids'][:76] + list(range(1000,1124)) + sample['left_ids'][106:]
    yield 'distant', 'long_break', left, sample['right'], labels, sample['right_ids']


    spin = carousel()
    ids = list(range(80))
    for name, order in [('clean', ids), ('loop', ids[:56]+ids[7:21]+ids[56:]),
                        ('skip', ids[:37]+ids[41:]), ('loop6', ids[:65]+ids[20:26]+ids[65:])]:
        yield 'held_out', 'carousel_'+name, spin, spin[order], ids, order


def labels(a, b):
    ca, cb = Counter(a), Counter(b)
    opportunities = {(i,j) for i,u in enumerate(a) for j,v in enumerate(b) if u == v}
    unique = {(i,j) for i,j in opportunities if ca[a[i]] == cb[b[j]] == 1}
    return unique, opportunities - unique


def decode(p):
    data = run(['ffmpeg', '-v', 'error', '-nostdin', '-threads', '1', '-i', p,
                '-pix_fmt', 'yuv420p', '-fps_mode', 'passthrough', '-threads', '1',
                '-f', 'rawvideo', '-']).stdout
    assert len(data) % SIZE == 0
    return [data[k:k+SIZE] for k in range(0, len(data), SIZE)]


def check(ff, paths, report, pictures, root, *, guard_chroma=False):
    graph = '[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1:guard_replays=1'
    graph += (':guard_chroma=1' if guard_chroma else '') + '[r][c]'
    cmd = [ff, '-v', 'info', '-nostats', '-nostdin', '-xerror']
    for p in paths:
        cmd += ['-threads', '1', '-i', p]
    cmd += ['-filter_complex', graph]
    output = [root/'ref.yuv', root/'test.yuv']
    for key, p in zip(('r', 'c'), output):
        cmd += ['-map', '['+key+']', '-threads', '1', '-fps_mode', 'passthrough',
                '-c:v', 'rawvideo', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', p]
    log = run(cmd).stderr.decode()
    counts = re.findall(r'framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)', log)
    assert len(counts) == 1
    assert list(map(int, counts[0])) == [len(pictures[0]), len(pictures[1]), len(report['pairs'])]
    lines = re.findall(r'pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) '
                       r'reference_pts=(-?\d+) candidate_pts=(-?\d+) steps=(\d+),(\d+),(\d+)', log)
    assert len(lines) == len(report['pairs'])
    for n, match in enumerate(lines):
        k, i, j, bits, lp, rp, *steps = map(int, match)
        assert k == n and [i,j,bits] == report['pairs'][n]
        assert steps == report['matched_steps'][n]
        assert lp*1000 == report['left_timing']['pts_us'][i]
        assert rp*1000 == report['right_timing']['pts_us'][j]
    for lane, p in enumerate(output):
        with p.open('rb') as f:
            for pair in report['pairs']:
                assert f.read(SIZE) == pictures[lane][pair[lane]]
            assert not f.read(1)


def compare(cli, ff, root, paths, raw, reverse):
    reports = []
    for guard in (False, True):
        flags = FLAGS + (['--guard-replays'] if guard else [])
        report = json.loads(run([cli, *flags, *paths], allowed=(0, 2)).stdout)
        assert report['settings'].get('guard_replays', False) == guard
        if guard:
            dest = root / ('reverse' if reverse else 'forward')
            dest.mkdir()
            check(ff, paths, report, raw, dest)
        reports.append(report)
    before, after = [set(map(tuple, r['pairs'])) for r in reports]
    assert after <= before
    for k, side in enumerate(('left', 'right')):
        assert {i for i, reason in reports[1][side+'_gaps'] if reason == 'possible_replay'} == {
            p[k] for p in before-after}
    return before, after


def trial(cli, ff, level, group, name, a, b, x, y):
    assert len(a) == len(x) and len(b) == len(y)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root/'ref.mkv', root/'test.mkv']
        encode(paths[0], a, 22)
        encode(paths[1], b, level)
        raw = list(map(decode, paths))
        changes = compare(cli, ff, root, paths, raw, False)
        swapped = compare(cli, ff, root, paths[::-1], raw[::-1], True)
        for normal, reverse in zip(changes, swapped):
            assert normal == {(j,i,d) for i,j,d in reverse}
    before, after = [{(i,j) for i,j,_ in pairs} for pairs in changes]
    gt, repeats = labels(x, y)
    return dict(group=group, case=name, crf=level, eligible=len(gt),
                correct=len(after & gt), missed=len(gt-after), lost=len((before-after) & gt),
                previous_repeats=len(before & repeats), repeats=len(after & repeats),
                previous_wrong=len(before-gt-repeats), wrong=len(after-gt-repeats),
                left_ids=x, right_ids=y, kept=sorted(after), withheld=sorted(before-after))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cli', type=Path)
    parser.add_argument('ff', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Keep assertions enabled and choose a new output path')
    rows, totals = [], {}
    for case in inputs():
        for q in (24, 38):
            item = trial(args.cli.resolve(), args.ff.resolve(), q, *case)
            rows.append(item)
            for group in ('all', item['group']):
                count = totals.setdefault(group, Counter())
                count.update(comparisons=1)
                count.update({k:v for k,v in item.items() if type(v) is int and k != 'crf'})
    print(json.dumps(totals, indent=2))
    with args.output.open('x') as f:
        json.dump(dict(totals=totals, rows=rows), f, separators=(',', ':'))
        f.write('\n')
    assert totals['all']['lost'] == 0
    assert totals['all']['repeats'] < totals['all']['previous_repeats']


if __name__ == '__main__':
    main()
