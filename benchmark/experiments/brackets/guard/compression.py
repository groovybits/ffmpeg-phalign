# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pressure-test 4:5 recovery with a separate compression and GOP sweep.

Use the seeds directory, its parent and benchmark on PYTHONPATH. Regenerate
the Akiyo and Crew references from the checked CIF cache. Each delivery is
constructed from raw pictures, and exact pre-encoding bytes determine IDs.
"""
import argparse
import json
from pathlib import Path
import tempfile

import challenges
import controls
import media
import run_seed


def _encode(path, pictures, crf, gop):
    media.ff('-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '352x288',
             '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264',
             '-threads', '1', '-crf', str(crf), '-g', str(gop), path, data=b''.join(pictures))
    challenges._verify(path, 30, 60)


def _changes(originals):
    """Single-picture changes. Also probe each plane and stronger blends at the proposed anchor."""
    y = challenges.Y
    for i, frame in enumerate(originals):
        for k in (i - 1, i + 1):
            if not 0 <= k < len(originals):
                continue
            donor = originals[k]
            altered = controls._mix(frame, donor, 1)
            if altered != frame:
                yield i, k, 'mix-01', altered
            if i != 38:
                continue
            for pct in (2, 3, 4, 8, 15, 25, 50):
                yield i, k, f'mix-{pct:02d}', controls._mix(frame, donor, pct)
            yield i, k, 'y', donor[:y] + frame[y:]
            yield i, k, 'chroma', frame[:y] + donor[y:]
            yield i, k, 'cb', frame[:y] + donor[y:y + y // 4] + frame[y + y // 4:]
            yield i, k, 'cr', frame[:y + y // 4] + donor[y + y // 4:]


def _sweep(root, cache, title, start):
    source = challenges._source(title, cache, root)
    name = f'{title}-{start:03d}'
    a = root / (name + '-a.mp4')
    trim = ['-vf', f'trim=start_frame={start},setpts=PTS-STARTPTS'] if start else []
    media.ff('-r', '24', '-i', source, *trim, '-frames:v', '48', '-pix_fmt', 'yuv420p',
             '-an', '-c:v', 'libx264', '-crf', '13', '-threads', '2', a)
    challenges._verify(a, 24, 48)
    originals = challenges._pictures(a, 48)
    ids = {frame: i for i, frame in enumerate(originals)}
    slots = challenges._pictures(a, 60, '-vf', 'fps=30')
    clean = [ids.get(f) for f in slots]
    media.ensure(len(ids) == 48 and clean == controls.CLEAN, 'Duplicate source or changed phase')
    for crf in ((16, 20, 23, 28) if start == 0 else (23,)):
        for gop in (12, 250):
            tag = f'{name}-q{crf}-g{gop}'
            b = root / (tag + '.mp4')
            _encode(b, slots, crf, gop)
            yield tag, a, b, clean, dict(kind='clean', title=title, start=start, crf=crf, gop=gop)
    if title != 'akiyo' or start != 0:
        return
    encoded = (root / (name + '-q23-g12.mp4')).read_bytes()
    for i, k, label, alt in _changes(originals):
        media.ensure(alt not in ids, 'Unexpected source collision')
        pictures = [alt if idx == i else orig for idx, orig in zip(clean, slots)]
        truth = [ids.get(f) for f in pictures]
        tag = f'{name}-q23-g12-{label}-{i:02d}-from-{k:02d}'
        b = root / (tag + '.mp4')
        _encode(b, pictures, 23, 12)
        yield tag, a, b, truth, dict(kind=label, source=i, donor=k, same_file=b.read_bytes() == encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cache', 'baseline', 'trial', 'out'):
        parser.add_argument('--' + key, type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for title in ('akiyo', 'crew'):
        for start in (0, 60, 120, 180, 240):
            with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
                for item in _sweep(Path(tmp), args.cache.resolve(), title, start):
                    rows.append(run_seed.audit(item, args.baseline.resolve(), args.trial.resolve()))
    args.out.write_text(''.join(json.dumps(r) + '\n' for r in rows))


if __name__ == '__main__':
    main()
