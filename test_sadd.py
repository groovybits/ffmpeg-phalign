"""Exercise the native phalign SADD option on lossless synthetic pictures."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def picture(index, shift=(0, 0, 0), motion=False, split=False):
    # The same luma ramp appears in every frame of the color-only sequence.
    y = bytes(60 + j % 32 * 3 + shift[0] for j in range(1024))
    if motion:
        y = bytes(48 + 128 * ((j // 4 * 17 + index * 53) % 97 < 48)
                  + shift[0] for j in range(1024))
    cb = bytes(55 + index * 5 + shift[1] * (-1 if split and j < 512 else 1)
               for j in range(1024))
    cr = bytes([165 - index * 3 + shift[2]]) * 1024
    return y + cb + cr


def test(ff, folder):
    def make(name, ids, **kw):
        path = folder / (name + '.mkv')
        data = b''.join(picture(i, **kw) for i in ids)
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-f', 'rawvideo',
                        '-pix_fmt', 'yuv444p', '-s', '32x32', '-r', '24',
                        '-i', 'pipe:0', '-c:v', 'ffv1', path],
                       input=data, check=True, timeout=30)
        return path

    def compare(name, ref, cand, *, sadd=True, empty=False):
        out = folder / name
        result = subprocess.run([sys.executable, Path(__file__).with_name('compare.py'),
                                 ff, ref, cand, out, *(['--sadd'] if sadd else [])],
                                timeout=30)
        assert result.returncode == (2 if empty else 0), name
        return json.loads((out / 'map.json').read_text())

    ids = [i for i in range(24) if i != 10]
    ref = make('ref', range(24))
    edit = make('edit', ids)
    assert not compare('default', ref, edit, sadd=False, empty=True)['pairs']
    report = compare('color', ref, edit)
    assert [(p['reference'], p['candidate']) for p in report['pairs']] == list(zip(ids, range(23)))
    assert [(p['side'], p['index']) for p in report['gaps']] == [('reference', 10)]
    assert all(p['sadd_match'] == 1 and p['distance'] == 0 and
               p['mean_abs_y_cb_cr'] == p['shift_y_cb_cr'] == [0, 0, 0]
               for p in report['pairs'])
    reverse = compare('reverse', edit, ref)
    assert [(p['candidate'], p['reference']) for p in reverse['pairs']] == list(zip(ids, range(23)))
    assert not compare('even-odd', make('even', range(0, 24, 2)), make('odd', range(1, 24, 2)),
                       empty=True)['pairs']

    # One step of a color ramp can mimic a one-frame timing offset.
    biased = make('biased', range(24), shift=(0, 5, -3))
    for name, a, b in [('bias', ref, biased), ('bias-reverse', biased, ref)]:
        report = compare(name, a, b, empty=True)
        assert not report['pairs'] and len(report['gaps']) == 48
        assert all(x['frames'] == 24 for x in report['observed'].values())

    # Global shifts on a hold do not imply a particular frame correspondence.
    hold = make('hold', [3] * 20)
    changed = make('changed', [3] * 20, shift=(6, 8, -4))
    assert not compare('hold-same', hold, hold, empty=True)['pairs']
    obs = compare('hold-changed', hold, changed, empty=True)['observed']
    assert obs['candidate']['frames'] == obs['reference']['frames'] == 20
    assert [b - a for a, b in zip(obs['reference']['mean_y_cb_cr'],
                                   obs['candidate']['mean_y_cb_cr'])] == [6, 8, -4]

    # Opposite changes in the two Cb halves must cancel only in the signed sum.
    a = make('moving', range(8), motion=True)
    b = make('shifted', range(8), motion=True, shift=(6, 8, -4), split=True)
    pairs = compare('shifts', a, b)['pairs']
    assert len(pairs) == 8 and all(p['mean_abs_y_cb_cr'] == [6, 8, 4] and
                                  p['shift_y_cb_cr'] == [6, 0, -4] for p in pairs), pairs

    # Both outputs must carry the same measurements when per-pair logging is off.
    graph = ('[0:v][1:v]phalign=sadd=1:log=0[a][b];'
             '[a]metadata=print:file=left.txt[l];[b]metadata=print:file=right.txt[r]')
    proc = subprocess.run([ff, '-nostdin', '-nostats', '-i', a, '-i', b,
                           '-filter_complex', graph, '-map', '[l]', '-map', '[r]', '-f', 'null', '-'],
                          cwd=folder, capture_output=True, text=True, timeout=30, check=True)
    assert not re.search(r'\] (pair=|gap |observed )', proc.stderr)
    for name in ('left.txt', 'right.txt'):
        meta = (folder / name).read_text().splitlines()
        for key, value in zip(('abs_y', 'abs_cb', 'abs_cr', 'sum_y', 'sum_cb', 'sum_cr'),
                              (384, 512, 256, 384, 0, -256)):
            assert meta.count(f'lavfi.phalign.{key}={value}') == 8, key
    print('PASS color-only edit, reverse, disjoint, biased ramps, holds, signed offsets and metadata')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions for this test.')
    with tempfile.TemporaryDirectory() as d:
        test(Path(sys.argv[1]).resolve(strict=True), Path(d))
