# SPDX-License-Identifier: LGPL-2.1-or-later
"""Build both archives and compare their public interfaces on a generated edit."""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
from tempfile import TemporaryDirectory

def archive_name(repo, expected):
    package = tomllib.loads((repo / 'Cargo.toml').read_text())['package']
    assert package['name'] == expected
    stem = expected + '-' + package['version']
    assert Path(stem).name == stem
    return stem


SCALE = ('split=2[a][b];[a]scale=32:32:flags=area,format=gray[y];'
         '[b]scale=32:32:flags=area,format=yuv444p,extractplanes=u+v[u][v];'
         '[y][u][v]vstack=inputs=3')
FLAGS = ('--phash mean64 --temporal --sadd --check-mixes --recover-overlays '
         '--relock --texture --blend-guard --context --guard-replays --guard-chroma').split()


def run(*args):
    return subprocess.check_output(args, timeout=180)


def read_media(prefix, video):
    meta = json.loads(run('ffprobe', '-v', 'error', '-select_streams', 'v:0',
                          '-show_entries', 'frame=pts:stream=time_base', '-of', 'json', video))
    step = Fraction(meta['streams'][0]['time_base']) * 1_000_000
    ticks = [row['pts'] for row in meta['frames']]
    micros = [round(value * step) for value in ticks]
    planes = run('ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-filter_threads', '1',
                 '-i', video, '-vf', SCALE, '-threads', '1', '-pix_fmt', 'gray',
                 '-fps_mode', 'passthrough', '-f', 'rawvideo', '-')
    assert len(ticks) == 120 and len(planes) == 120 * 3072
    Path(prefix + '.raw').write_bytes(planes)
    for ext, values in [('pts', micros), ('ticks', ticks)]:
        Path(prefix + '.' + ext).write_text(''.join(f'{v}\n' for v in values))
    return micros


def verify(cli, patched):
    videos = [Path('demo') / name for name in ('reference.mkv', 'edited.mp4')]
    us = [read_media(k, video) for k, video in zip('ab', videos)]
    # Index 27 was dropped. Black was inserted at output position 77.
    expected = [(i, i - int(27 < i <= 77)) for i in range(120) if i != 27]
    for step in (1, -1):
        out = json.loads(run(cli, *FLAGS, *videos[::step]))
        assert [(i, j) for i, j, d in out['pairs']] == [pair[::step] for pair in expected]
        assert [out[side + '_timing']['pts_us'] for side in ('left', 'right')] == us[::step]
        if step == 1:
            forward = out['pairs']
            Path('pairs.txt').write_text(''.join(f'{i} {j} {d}\n' for i, j, d in forward))
        else:
            assert out['pairs'] == [[j, i, d] for i, j, d in forward]
    print('CLI matched 119/119 expected pairs in both orders with original timestamps', flush=True)
    subprocess.run(['cargo', 'run', '--locked', '--offline', '--', patched, *videos],
                   check=True, timeout=180)


def check(args):
    core = archive_name(args.core, 'framealign')
    helper = archive_name(args.filter, 'ffmpeg-phalign')
    os.environ['CARGO_TARGET_DIR'] = str(Path.cwd() / 'target')
    for repo in [args.core, args.filter]:
        run('cargo', 'package', '--offline', '--locked', '--manifest-path', repo / 'Cargo.toml')
    # cargo package verifies by extracting and building each archive.
    run('cargo', 'install', '--offline', '--locked', '--path', Path('target/package') / core,
        '--root', Path.cwd() / 'install')
    cli = Path('install/bin/framealign')
    run(sys.executable, args.core / 'motion.py', cli, '--generate', 'demo')
    Path('src').mkdir()
    shutil.copyfile(Path(__file__).resolve().with_name('main.rs'), 'src/main.rs')
    Path('Cargo.toml').write_text(f"""[package]
name = "crate-check"
version = "0.0.0"
edition = "2021"
publish = false

[dependencies]
framealign = {{path = "target/package/{core}"}}
ffmpeg-phalign = {{path = "target/package/{helper}"}}
""")
    run('cargo', 'generate-lockfile', '--offline')
    verify(cli, args.patched)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions for this test.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('filter', type=Path)
    parser.add_argument('patched', type=Path)
    options = parser.parse_args()
    for key, value in vars(options).items():
        setattr(options, key, value.resolve(strict=True))
    start = Path.cwd()
    with TemporaryDirectory() as temp:
        try:
            os.chdir(temp)
            check(options)
        finally:
            os.chdir(start)
