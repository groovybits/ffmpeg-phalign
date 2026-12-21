"""Measure one H.264 output against three reference timelines at 48 fps."""
import argparse
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np

from test_repeated_detail import frontends
from test_replays import moving, run

PIXELS = 256*144
SIZE = PIXELS*3//2
RAW = ['-f', 'rawvideo', '-s', '256x144', '-pix_fmt', 'yuv420p']
BASE = ['-nostdin', '-v', 'error', '-threads', '1', '-filter_threads', '1']


def convert(source):
    data = run(['ffmpeg', *BASE, *RAW, '-r', '24', '-i', '-',
                '-vf', 'minterpolate=fps=48:mi_mode=blend:scd=none',
                '-frames:v', '96', '-fps_mode', 'passthrough', '-threads', '1',
                '-f', 'rawvideo', '-'], source[::2].tobytes()).stdout
    result = np.frombuffer(data, dtype='u1').reshape(96, SIZE)
    assert np.array_equal(source[:96:2], result[::2])
    both = source[:96:2].astype(int) + source[2:98:2].astype(int)
    assert np.array_equal((both+1)//2, result[1::2])
    return result


def write(path, data, rate, compress=False):
    options = (['libx264', '-preset', 'veryfast', '-crf', '24'] if compress else ['ffv1'])
    run(['ffmpeg', *BASE, '-n', *RAW, '-r', str(rate), '-i', '-',
         '-c:v', *options, '-threads', '1', '-fps_mode', 'passthrough', path], data.tobytes())
    ticks = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                           '-show_entries', 'stream=time_base:frame=pts', '-of', 'json', path]).stdout)
    assert ticks['streams'][0]['time_base'] == '1/1000'
    pts = [r['pts'] for r in ticks['frames']]
    assert pts == [(i*1000+rate//2)//rate for i in range(len(data))]
    raw = run(['ffmpeg', *BASE, '-i', path, '-pix_fmt', 'yuv420p',
               '-fps_mode', 'passthrough', '-threads', '1', '-f', 'rawvideo', '-']).stdout
    if not compress:
        assert raw == data.tobytes()
    return pts, np.frombuffer(raw, dtype='u1').reshape(len(data), SIZE)


def measure(ff, folder, coded, ref, decoded, target):
    import subprocess
    graph = ('[0:v]split=3[d1][d2][d3];[1:v]split=3[r1][r2][r3];'
             '[d1][r1]psnr=stats_file=p.txt[p];[d2][r2]ssim=stats_file=s.txt[s];'
             '[d3][r3]libvmaf=log_fmt=json:log_path=v.json:n_threads=1[v]')
    subprocess.run([ff, *BASE, '-xerror', '-i', coded, '-i', ref, '-filter_complex', graph,
                    '-map', '[p]', '-map', '[s]', '-map', '[v]', '-f', 'null', '-'],
                   check=True, timeout=60, cwd=folder)
    ps = (folder/'p.txt').read_text().splitlines()
    ss = (folder/'s.txt').read_text().splitlines()
    vm = json.loads((folder/'v.json').read_text())['frames']
    assert len(ps) == len(ss) == len(vm) == len(target) == 96
    mse = np.mean((decoded.astype(float)-target)**2, axis=1)
    for i, (p, s, v) in enumerate(zip(ps, ss, vm)):
        assert p.startswith(f'n:{i+1} ') and s.startswith(f'n:{i+1} ') and v['frameNum'] == i
        assert abs(float(re.search(r'mse_avg:([0-9.]+)', p)[1])-mse[i]) < .0051
    similarity = np.array([float(re.search(r'All:([0-9.-]+)', s)[1]) for s in ss])
    quality = np.array([v['metrics']['vmaf'] for v in vm])

    def summary(ix):
        return dict(frames=len(mse[ix]), psnr_db=round(float(10*np.log10(255**2/mse[ix].mean())), 4),
                    ssim=round(float(similarity[ix].mean()), 6),
                    vmaf=round(float(quality[ix].mean()), 4))
    return dict(full=summary(slice(None)), original=summary(slice(None, None, 2)),
                midpoint=summary(slice(1, None, 2)))


def trial(cli, ff, root):
    source = moving(1307, 100)
    blended = convert(source)
    coded = root/'delivery.mkv'
    ticks, decoded = write(coded, blended, 48, True)
    references = dict(earlier=np.repeat(source[:96:2], 2, axis=0),
                      blend=blended, true_motion=source[:96])
    metrics = {}
    for name, target in references.items():
        folder = root/name
        folder.mkdir()
        ref = folder/'ref.mkv'
        ref_pts, _ = write(ref, target, 48)
        assert ticks == ref_pts
        metrics[name] = measure(ff, folder, coded, ref, decoded, target)
    assert len({r['original']['psnr_db'] for r in metrics.values()}) == 1
    assert len({r['original']['ssim'] for r in metrics.values()}) == 1
    # Supply only the actual 24 fps input and coded delivery to the matchers.
    original = root/'original.mkv'
    pts, _ = write(original, source[::2], 24)
    maps = frontends(cli, ff, root, [original, coded], [pts, ticks])
    assert not maps['proposals']
    del maps['proposals']
    return dict(metrics=metrics, source_pts_ms=pts, delivery_pts_ms=ticks, **maps)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ff', 'output'):
        parser.add_argument(key, type=lambda v: Path(v).resolve())
    args = parser.parse_args()
    if not __debug__ or args.output.exists():
        parser.error('Enable assertions and choose a fresh output filename')
    with TemporaryDirectory() as folder:
        result = trial(args.cli, args.ff, Path(folder))
    with args.output.open('x') as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write('\n')
    print(result['metrics'])
    for name in ('shared', 'native', 'possible_mixtures'):
        print(name, len(result[name]), 'on original positions',
              sum(j == 2*i for i, j in result[name]))


if __name__ == '__main__':
    main()
