# SPDX-License-Identifier: LGPL-2.1-or-later
"""Identify true source interventions that cannot be distinguished after encoding.

Set PYTHONPATH to the benchmark and cadence-repeat directories. Use the
same cached Akiyo CIF source as challenges.cases. FRAMEALIGN_FFMPEG selects
the thumbnail decoder, while ffmpeg on PATH encodes the H.264 files.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import challenges
import controls
import media

LAYOUT = ('settb=expr=1/1000000,showinfo=checksum=0,split=2[grayin][colorin];'
          '[grayin]scale=32:32:flags=area,format=gray[yl];'
          '[colorin]scale=32:32:flags=area,format=yuv444p,extractplanes=u+v[cb][cr];'
          '[yl][cb][cr]vstack=inputs=3')


def _encode(out, pictures):
    media.ff('-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '352x288',
             '-framerate', '30', '-i', 'pipe:0', '-an', '-c:v', 'libx264',
             '-threads', '1', '-crf', '16', '-g', '250', out, data=b''.join(pictures))
    challenges._verify(out, 30, 60)


def _thumbnails(ff, path):
    data = subprocess.check_output(
        [ff, '-nostdin', '-hide_banner', '-loglevel', 'error', '-nostats', '-xerror',
         '-protocol_whitelist', 'file,pipe', '-i', path, '-map', '0:v:0', '-an', '-sn',
         '-dn', '-vf', LAYOUT, '-fps_mode', 'passthrough', '-threads:v', '1',
         '-f', 'rawvideo', 'pipe:1'], timeout=30)
    media.ensure(len(data) == 60 * 3072, 'Unexpected thumbnail size')
    return data


def cases(root, cache):
    """Try each valid adjacent donor separately. Yield changed inputs only.

    Indices are zero based. File, pixel and thumbnail equalities each compare
    the entire 60-frame candidate to a clean run through the same encoder.
    These are nested counts, so a byte-identical file counts in all three.
    """
    root, cache = Path(root).resolve(), Path(cache).resolve()
    ff = os.environ.get('FRAMEALIGN_FFMPEG', 'ffmpeg')
    media.room(root, challenges.FLOOR)
    path = challenges._source('akiyo', cache, root)
    a = root / 'isolated-a.mp4'
    media.ff('-r', '24', '-i', path, '-frames:v', '48', '-pix_fmt', 'yuv420p',
             '-an', '-c:v', 'libx264', '-crf', '13', '-threads', '2', a)
    pictures = challenges._pictures(a, 48)
    ids = {pic: i for i, pic in enumerate(pictures)}
    slots = challenges._pictures(a, 60, '-vf', 'fps=30')
    media.ensure(len(ids) == 48 and [ids.get(f) for f in slots] == controls.CLEAN,
                 'Unexpected source identity or phase')
    clean = root / 'isolated-clean.mp4'
    _encode(clean, slots)
    encoded = clean.read_bytes()
    raw = challenges._pictures(clean, 60)
    thumbs = _thumbnails(ff, clean)

    for i, source in enumerate(pictures):
        affected = [j for j, k in enumerate(controls.CLEAN) if i == k]
        for donor in (i - 1, i + 1):
            if not 0 <= donor < len(pictures):
                continue
            altered = controls._mix(source, pictures[donor], 1)
            if altered == source:
                continue
            media.ensure(altered not in ids, 'Unexpected source collision')
            diff = sum(x != y for x, y in zip(source, altered))
            clip = slots.copy()
            for j in affected:
                clip[j] = altered
            truth = [ids.get(pic) for pic in clip]
            name = f'isolated-{i:02d}-from-{donor:02d}'
            b = root / (name + '.mp4')
            _encode(b, clip)
            frames = challenges._pictures(b, 60)
            packed = _thumbnails(ff, b)
            details = dict(source=i, donor=donor, deliveries=affected, changed_samples=diff,
                           same_file=b.read_bytes() == encoded, same_pixels=frames == raw,
                           same_thumbnails=thumbs == packed)
            media.ensure(not details['same_file'] or details['same_pixels'],
                         'Pixel mismatch after decoding identical files')
            media.ensure(not details['same_pixels'] or details['same_thumbnails'],
                         'Thumbnail mismatch after decoding identical frames')
            yield name, a, b, truth, details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cache', 'out'):
        parser.add_argument('--' + key, type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        rows = [dict(case=name, truth=truth, **details)
                for name, _, _, truth, details in cases(Path(tmp), args.cache)]
    args.out.write_text(json.dumps(rows, indent=2) + '\n')
    print('Changed', len(rows), 'unchanged after rounding', 94 - len(rows))
    for key in ('same_file', 'same_pixels', 'same_thumbnails'):
        subset = [r for r in rows if r[key]]
        print(key, len(subset), 'cases affecting sources', sorted({r['source'] for r in subset}))


if __name__ == '__main__':
    main()
