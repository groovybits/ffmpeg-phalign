"""Do independently moving chroma regions resolve ambiguous ticks or expose bad pairs?"""
import argparse
from collections import Counter
from itertools import chain
import json
from pathlib import Path
import struct
import subprocess

import numpy as np

from test_compound import native
from test_region_fusion import color_clock, extra
from test_regions import HERE, inputs, labels, trial, variants


def orbit(seed):
    """A color-only disc orbits over steady luma. A fixed logo overlays a moving program."""
    y, x = np.indices((144, 256))
    v, u = y[::2, ::2]//2, x[::2, ::2]//2
    field = np.random.default_rng(seed).integers(0, 150, (18, 32))
    frames = []
    for t in range(128):
        k = t//2
        lum = 46+field[(y+2*k)//8 % 18, (x-3*k)//8 % 32]
        lum[x >= 128] = 119
        logo = (x < 48) & (y < 32)
        lum[logo] = np.where((x[logo]+y[logo]) % 11 < 6, 86, 219)
        theta = 6*np.pi*t/128
        disc = (u-95-21*np.cos(theta))**2+(v-35-21*np.sin(theta))**2 < 8**2
        cb = np.where(disc, 59, 175)
        cr = np.where(disc, 183, 74)
        cb[logo[::2, ::2]] = 142
        cr[logo[::2, ::2]] = 104
        frames.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    src = np.asarray(frames, dtype='u1')
    assert np.array_equal(src[::2, :256*144], src[1::2, :256*144])
    assert len(set(map(bytes, src))) == 128
    return src


def fresh():
    src = orbit(84601)
    left = list(range(0, 128, 2))
    lookup = {bytes(p): i for i, p in enumerate(src)}
    for case, target, ids in variants(src):
        assert [lookup.get(bytes(p)) for p in target] == ids
        for crf in (28, 39):
            yield 'orbit', case, crf, src[::2], target, left, ids
    other = orbit(7109)[::2]
    assert set(map(bytes, other)).isdisjoint(lookup)
    assert np.array_equal(other[:, 256*144:], src[::2, 256*144:])
    for crf in (28, 39):
        yield 'orbit', 'twins', crf, src, src, list(range(128)), list(range(128))
        yield 'orbit', 'other_program', crf, src[::2], other, left, list(range(128, 192))


def one_plane():
    """Keep the same orbit moving in just one color plane."""
    for name in ('only_cb', 'only_cr'):
        src = orbit(84601)
        start = 256*144 + (128*72 if name == 'only_cb' else 0)
        src[:, start:start+128*72] = 128
        assert len(set(map(bytes, src))) == 128
        for crf in (28, 39):
            yield name, 'twins', crf, src, src, list(range(128)), list(range(128))
            yield name, 'odd', crf, src[::2], src[1::2], list(range(0, 128, 2)), list(range(1, 128, 2))


def challenges():
    """Put mixtures directly into ambiguous twin runs, including short restarts."""
    for scene, src in [('color_clock', color_clock()), ('orbit', orbit(84601))]:
        lookup = {bytes(p): i for i, p in enumerate(src)}
        rows = np.arange(128)
        for pattern, changed in [('all', rows), ('pulse', np.array([*range(32, 39), 72]))]:
            for weight in (5, 15, 25):
                edited = src.copy()
                twin = changed ^ 1
                edited[changed] = ((100-weight)*src[changed].astype(int)
                                   + weight*src[twin].astype(int)+50)//100
                assert np.array_equal(edited[:, :256*144], src[:, :256*144])
                ids = [None if i in changed else i for i in range(128)]
                assert [lookup.get(bytes(p)) for p in edited] == ids
                for crf in (28, 39):
                    yield scene, f'{pattern}_{weight}', crf, src, edited, rows.tolist(), ids


def probe(binary, a, b):
    data = struct.pack('<HH', len(a), len(b)) + b''.join(a+b)
    line = subprocess.check_output([binary, '--chroma'], input=data, timeout=30).decode()
    return [json.loads(x.replace('(', '[').replace(')', ']')) for x in line.split('|')]


def profiles(row):
    sets = {key: {(i, j) for i, j, vote in row['votes'] if vote & (1 << k)}
            for k, key in enumerate(['global', 'luma', 'cb', 'cr', 'distinct', 'center',
                                     'conflict', 'persistent'])}
    centered = sets['center']
    sets['three'] = {(i, j) for i, j in centered
                     if (i-1, j-1) in centered and (i+1, j+1) in centered}
    base = set(map(tuple, row['shared']))
    assert sets['persistent'] <= sets['conflict'] <= base
    assert sets['three'] <= centered <= sets['distinct']
    for key, proposals in sets.items():
        if key not in ('persistent', 'conflict'):
            assert base.isdisjoint(proposals)
    return dict(shared=base, native=set(map(tuple, row['native'])), **sets)


def summarize(rows):
    total = Counter()
    for row in rows:
        good, repeat = labels(row['left'], row['right'])
        total.update(trials=1, eligible=len(good))
        for key, pairs in profiles(row).items():
            total[key+'_correct'] += len(pairs & good)
            total[key+'_repeat'] += len(pairs & repeat)
            total[key+'_wrong'] += len(pairs-good-repeat)
            if key in ('shared', 'native'):
                total[key+'_missed'] += len(good-pairs)
    return dict(sorted(total.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'probe', 'output'):
        parser.add_argument(key, type=lambda v: Path(v).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh result file')
    previous = json.loads((HERE/'region-fusion.json').read_text())['rows']
    rows = []
    for item, old in zip(chain(inputs(), extra()), previous, strict=True):
        r = trial(args, *item, runner=probe, compare_native=native)
        assert all(r[k] == old[k] for k in old if k != 'votes')
        assert [[i, j, m & 3] for i, j, m in r['votes'] if m & 3] == [
            [i, j, ((m >> 14) & 1) | ((m >> 17) & 2)] for i, j, m in old['votes']
            if m & (16384 | 262144)]
        rows.append(r)
    assert len(rows) == 118
    rows.extend(trial(args, *item, runner=probe, compare_native=native) for item in fresh())
    assert len(rows) == 136
    rows.extend(trial(args, *item, runner=probe, compare_native=native) for item in one_plane())
    assert len(rows) == 144
    rows.extend(trial(args, *item, runner=probe, compare_native=native) for item in challenges())
    save(rows, args.output)


def save(rows, path):
    assert len(rows) == 168
    totals = dict(previous=summarize(rows[:102]), strip=summarize(rows[102:118]),
                  orbit=summarize(rows[118:136]), single=summarize(rows[136:144]),
                  challenges=summarize(rows[144:]))
    with path.open('x') as f:
        json.dump(dict(totals=totals, rows=rows), f, separators=(',', ':'))
        f.write('\n')
    print(totals)


if __name__ == '__main__':
    main()
