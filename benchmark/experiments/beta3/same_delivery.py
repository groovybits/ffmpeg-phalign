# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare encoded video, decoded samples and timestamps for conflicting source histories."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from weak_donors import FOLLOWERS, blend, ensure, lines, m, reference, SAVED as DONORS

SAVED = HERE/'same-delivery.jsonl'


def twins(rows):
    for row in rows:
        if row['offset'] == 0:
            base = row
        if row['changed_samples'] and row['decoded'] == base['decoded']:
            ensure(base['spec'] == row['spec'] and base['target'] == row['target'], 'Mismatched trial')
            for field in ('pairs', 'removed'):
                ensure(base['result'][field] == row['result'][field], 'Different matcher decisions')
            yield base, row


def encode(tmp, a, row):
    b = list(a)
    j, offset = row['target'], row['offset']
    gop, crf, bf = row['spec']
    for i in FOLLOWERS:
        b[i-1] = m.mix(a[i-1], a[i], 12)
    b[j] = blend(a[j], a[j+offset], row['parts_per_400'])
    count = sum(x != y for x, y in zip(a[j], b[j], strict=True))
    ensure(count == row['changed_samples'], 'Different source changes')
    path = tmp / ('changed.mkv' if count else 'baseline.mkv')
    m.ff(*m.raw_input(m.CLOCK), '-an', '-threads', '1', '-c:v', 'libx264',
         '-preset', 'veryfast', '-crf', str(crf), '-x264-params',
         f'keyint={gop}:scenecut=0:bframes={bf}:threads=1', path, data=b''.join(b))
    payload = m.ff('-i', path, '-map', '0:v:0', '-c:v', 'copy',
                   '-bsf:v', 'h264_mp4toannexb', '-f', 'h264', '-')
    meta = json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-protocol_whitelist', 'file,pipe', '-select_streams', 'v:0',
         '-show_entries', 'stream=time_base:frame=pts', '-of', 'json', '-threads', '1', path],
        timeout=45))
    ensure(len(meta['frames']) == m.N and len(meta['streams']) == 1, 'Wrong picture count')
    timebase = meta['streams'][0]['time_base']
    stamps = [f['pts'] for f in meta['frames']]
    pixels = b''.join(m.decode(path, m.N))
    ensure(sha256(pixels).hexdigest() == row['decoded'][1] and payload, 'Video changed')
    return b''.join(b), payload, pixels, timebase, stamps


def generate(args, pairs):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(root, floor)
    a = reference('mobile', args.cache, root, floor)
    with args.out.open('x') as out:
        for base, edited in pairs:
            m.room(root, floor)
            with TemporaryDirectory(dir=root) as d:
                original, changed = [encode(Path(d), a, row) for row in (base, edited)]
                ensure(original[0] != changed[0], 'Same source')
                ensure(original[2:] == changed[2:], 'Pictures or timing changed')
                row = {k: edited[k] for k in ('spec', 'target', 'offset', 'parts_per_400', 'changed_samples')}
                row.update(inputs=[sha256(x[0]).hexdigest() for x in (original, changed)],
                           h264=[sha256(x[1]).hexdigest() for x in (original, changed)],
                           same_payload=original[1] == changed[1], decoded=edited['decoded'][1],
                           time_base=original[3], pts=original[4])
                print(json.dumps(row, separators=(',', ':')), file=out, flush=True)


def verify(rows, pairs):
    total = 0
    for row, (_, edited) in zip(rows, pairs, strict=True):
        ensure(all(row[k] == edited[k] for k in ('spec', 'target', 'offset', 'parts_per_400',
                                                  'changed_samples')), 'Wrong twin')
        ensure(row['decoded'] == edited['decoded'][1] and len(row['inputs']) == 2 and
               len(set(row['inputs'])) == 2 and len(row['h264']) == 2 and
               (len(set(row['h264'])) == 1) == row['same_payload'], 'Bad twin evidence')
        ensure(row['time_base'] == '1/1000' and
               row['pts'] == [(i*1001+15)//30 for i in range(m.N)], 'Different clock')
        total += row['same_payload']
    print(len(rows), 'indistinguishable decoded streams,', total, 'identical Annex B streams')
    return total


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'cache', 'donors'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    pairs = list(twins(lines(args.donors or DONORS)))
    ensure(pairs, 'Expected at least one twin')
    if args.out:
        ensure(args.cache and args.floor_gib >= 0, 'Missing input')
        generate(args, pairs)
    rows = lines(args.out or SAVED)
    verify(rows, pairs)
    if SAVED.exists() and args.out:
        ensure(rows == lines(SAVED), 'Different delivery')
