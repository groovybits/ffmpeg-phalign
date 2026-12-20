"""Isolate codec history on an unchanged tail after a sequence of mixtures."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from hidden_motion import render
from test_exposure import edit, maps
from test_motion_windows import gray
from test_paired_zoom import encode


def write(path, frames, force):
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-n', '-filter_threads', '1',
           '-f', 'rawvideo', '-s', '256x144', '-pix_fmt', 'yuv420p', '-r', '30',
           '-i', '-', '-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast', '-threads', '1']
    if force:
        cmd.extend(['-force_key_frames', 'expr:eq(n,69)'])
    subprocess.run([*cmd, '-fps_mode', 'passthrough', path],
                   input=frames.tobytes(), check=True, timeout=60)
    probe = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                     '-show_entries', 'frame=key_frame', '-of', 'json', path],
                                    timeout=60)
    flags = [i for i, f in enumerate(json.loads(probe)['frames']) if f['key_frame']]
    if force:
        assert 69 in flags
    return flags


def compare(root, cli, ff):
    source = render('courtyard')
    edited, modified = edit(source, 15)
    assert max(modified) == 68 and np.array_equal(source[69:], edited[69:])
    ref = root/'reference.mkv'
    encode(ref, source)
    for force in (False, True):
        clean, mixed = [root/f'{label}-{force}.mkv' for label in ('clean', 'mixed')]
        key_clean = write(clean, source, force)
        key_mixed = write(mixed, edited, force)
        x, y = gray(clean).astype(np.int16), gray(mixed).astype(np.int16)
        errors = np.abs(x[69:]-y[69:])
        assert len(errors) == 11
        good, _ = maps(cli, ff, ref, clean)
        observed, held = maps(cli, ff, ref, mixed)
        yield dict(force=force, clean_keys=key_clean, mixed_keys=key_mixed,
                   changed_thumbnails=int(errors.any(axis=(1, 2)).sum()),
                   mean_absolute_differences=errors.mean(axis=(1, 2)).tolist(),
                   clean_69=(69, 69) in good, mixed_69=(69, 69) in observed,
                   withheld=sorted(held))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cli', type=Path)
    p.add_argument('ffmpeg', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new filename')
    with TemporaryDirectory() as tmp:
        rows = list(compare(Path(tmp), args.cli.resolve(strict=True), args.ffmpeg.resolve(strict=True)))
    with args.output.open('x') as f:
        json.dump(rows, f, indent=2)
        f.write('\n')
    print(rows)
