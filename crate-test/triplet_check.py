# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated three-picture color study. No quality scores or map changes."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

from check import SCALE
from dual_hints import controls, encode, measure, reverse
from pulse_hints import fresh


def decode_both(path):
    from test_replays import decode, run
    raw = decode(path)
    small = run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1',
                 '-filter_threads', '1', '-i', path, '-vf', SCALE, '-threads', '1',
                 '-pix_fmt', 'gray', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-']).stdout
    assert len(small) == len(raw)*3072
    return raw, dict(native=[r[256*144:] for r in raw],
                     thumb=[small[k+1024:k+3072] for k in range(0, len(small), 3072)])


def series():
    # One control per group followed by the stamped variants. None of the
    # schedules, stamp locations or clean controls are passed to the Rust probe.
    for gop, case in fresh():
        yield 'prior', gop, case
    for label, q, a, b, ids, x, y, marks in controls():
        if label == 'late':
            yield 'late', None, (label, q, a, b, ids, x, y, marks)


def held_out():
    from test_replays import moving
    pcm = np.random.default_rng(713521).integers(-10200, 10200, (96, 1600))
    src = moving(88135, 96)
    for i in range(10, 86):
        src[i] = src[9]
        y = src[i, :256*144].reshape(144, 256)
        r, c = 20+round(1.3*(i-10)), 123+round(85*np.cos(i/8))
        y[r:r+6, c:c+7] = 224
        y[r:r+4, c+2:c+5] = 18
    for i, frame in enumerate(src):
        uv = frame[256*144:].reshape(2, 72, 128)
        # A small, high-contrast graphic on *both* sides.
        u = 32+(i//2) % 10
        uv[1, 10:14, u:u+6] = 212
    assert len(set(map(bytes, src))) == 96
    ids = [i for i in range(96) if not 37 <= i < 43]
    for q in (27, 35):
        yield 'new', 18, ('shared', q, src, src[ids], ids, pcm, pcm[ids], set())
        for h, w in ((2, 2), (3, 4), (6, 6)):
            for level in (12, 24, 48):
                b = src[ids]
                marks = set(range(6, 90, 9))
                for j in marks:
                    uv = b[j, 256*144:].reshape(2, 72, 128)
                    r, c = 40+j % 7, 62+(2*j) % 15
                    stripe = uv[1, r:r+h, c:c+w]
                    assert stripe.shape == (h, w) and stripe.min() >= 16+level
                    stripe -= level
                name = f'{h}x{w}-{level}'
                yield 'new', 18, (name, q, src, b, ids, pcm, pcm[ids], marks)


def singles():
    # Fixed before running this phase sweep. The source, codec and matched
    # clean control are unchanged. Only one stamp in one picture is different.
    for _, gop, case in held_out():
        label, crf, left, _, ids, x, y, _ = case
        if label == 'shared':
            yield 'single', gop, case
        elif label in ('2x2-12', '3x4-24', '6x6-48'):
            size, level = label.split('-')
            h, w = map(int, size.split('x'))
            for j in range(27, 33):
                b = left[ids]
                uv = b[j, 256*144:].reshape(2, 72, 128)
                patch = uv[1, 43:43+h, 65:65+w]
                assert patch.min() >= 16+int(level)
                patch -= int(level)
                assert np.array_equal(np.flatnonzero(np.any(b != left[ids], axis=1)), [j])
                yield 'single', gop, (label+'@'+str(j), crf, left, b, ids, x, y, {j})


def independent():
    """New textures and opposite chroma polarity after freezing the tile rule."""
    from test_replays import moving
    for kind, seed, gop in [('trace', 310573, 16), ('pan', 925761, 23)]:
        src = moving(seed, 96)
        pcm = np.random.default_rng(seed+1).integers(-9800, 9800, (96, 1600))
        if kind == 'trace':
            for i in range(9, 84):
                src[i] = src[8]
                y = src[i, :256*144].reshape(144, 256)
                r, c = 59+round(38*np.sin(i/9)), 20+2*i
                y[r:r+8, c:c+4] = 210
                y[r:r+3, c:c+4] = 24
        for i, frame in enumerate(src):
            # Shared brief graphic on both sides, away from the edited patch.
            if i % 7 == 3:
                frame[256*144:].reshape(2, 72, 128)[0, 9:13, 83:89] = 204
        assert len(set(map(bytes, src))) == len(src)
        ids = [i for i in range(96) if not 42 <= i < 48]
        for q in (25, 34):
            yield 'extra', gop, ('shared', q, src, src[ids], ids, pcm, pcm[ids], set())
            for level in (24, 48):
                b = src[ids]
                marks = set(range(7, 90, 9))
                for j in marks:
                    uv = b[j, 256*144:].reshape(2, 72, 128)
                    r, c = 28+j % 13, 30+(3*j) % 29
                    patch = uv[0, r:r+3, c:c+4]
                    assert patch.max() <= 240-level
                    patch += level
                name = f'{kind}-cb-{level}'
                yield 'extra', gop, (name, q, src, b, ids, pcm, pcm[ids], marks)


def elementary(path):
    from test_replays import run
    return run(['ffmpeg', '-v', 'error', '-nostdin', '-i', path, '-map', '0:v:0',
                '-c:v', 'copy', '-f', 'h264', '-']).stdout


def review(tool, scale, a, b, pairs):
    # The protocol contains only indices and the two decoded pictures' chroma.
    stream = bytearray()
    for i, j in sorted(pairs):
        stream.extend(struct.pack('<II', i, j))
        stream.extend(a[i])
        stream.extend(b[j])
    result = subprocess.run([tool, scale], input=stream, stdout=subprocess.PIPE,
                            check=True, timeout=30).stdout
    rows = {}
    for line in result.splitlines():
        i, j, *fields = map(int, line.split())
        assert (i, j) not in rows and len(fields) == (20 if scale == 'thumb' else 15)
        rows[i, j] = [tuple(fields[k:k+5]) for k in range(0, len(fields), 5)]
    assert rows.keys() == {(i, j) for i, j in pairs
                           if (i-1, j-1) in pairs and (i+1, j+1) in pairs}
    return rows


def symmetric(tool, scale, a, b, pairs):
    direct = review(tool, scale, a, b, pairs)
    other = review(tool, scale, b, a, reverse(pairs))
    for (i, j), witnesses in direct.items():
        assert witnesses == [(rise, -delta, p, x, y) for rise, delta, p, x, y in other[j, i]]
    return direct


def annotation(left, right, ids, marks):
    # Map the single rectangular edit to its native chroma extent after detection.
    regions = {}
    for j, i in enumerate(ids):
        mask = (left[i] != right[j])
        assert bool(mask.any()) == (j in marks)
        if j not in marks:
            continue
        assert not mask[:256*144].any()
        planes, ys, xs = np.nonzero(mask[256*144:].reshape(2, 72, 128))
        assert planes.min() == planes.max()
        regions[j] = tuple(map(int, (planes.min(), xs.min(), ys.min(), xs.max()+1, ys.max()+1)))
    return regions


def overlap(scale, region, witness, side=1):
    _, _, p, x, y = witness
    plane, x0, y0, x1, y1 = region
    if scale == 'native':
        return p == plane and x < x1 and y < y1 and x+3 > x0 and y+3 > y0
    # Nominal area footprint. It makes no assumptions about the scaler's taps.
    return (p == plane and 4*x < x1 and 4*(x+side) > x0 and
            72*y < 32*y1 and 72*(y+side) > 32*y0)


def count(rows, scale, pairs, correct, edits, protected):
    scope = rows.keys() & pairs
    result = dict(examined=len(scope), protected_context=len(scope & protected),
                  clean_context=len(scope & correct),
                  edit_context=sum(j in edits for i,j in scope))
    rules = [('rise', (0,)), ('quiet', (1,)), ('strong', (2,)), ('union', (1, 2))]
    if scale == 'thumb':
        rules.extend([('tile', (3,)), ('combined', (1, 2, 3))])
    for key, slots in rules:
        flags = {(i, j) for i, j in scope if any(rows[i, j][s][0] for s in slots)}
        located = sum(j in edits and any(rows[i,j][s][0] and overlap(scale, edits[j], rows[i,j][s], 2 if s == 3 else 1)
                                           for s in slots) for i,j in flags)
        result[key] = dict(clean_flags=len(flags & correct), edit_flags=sum(j in edits for _,j in flags),
                           localized=located, protected_lost=len(flags & protected))
    return result


def visibility(raw, baseline, patches):
    out = dict(frame_equal=0, plane_equal=0, patch_equal=0, thumb_uv_equal=0, triplet_equal=0)
    a, af = raw
    b, bf = baseline
    out.update(clip_equal=int(a == b), native_uv_triplet=0, thumb_uv_triplet=0)
    for j, (p, x, y, x1, y1) in patches.items():
        def plane(side):
            return np.frombuffer(side['native'][j], np.uint8).reshape(2, 72, 128)[p]
        out['frame_equal'] += a[j] == b[j]
        out['plane_equal'] += np.array_equal(plane(af), plane(bf))
        out['patch_equal'] += np.array_equal(plane(af)[y:y1,x:x1], plane(bf)[y:y1,x:x1])
        out['thumb_uv_equal'] += af['thumb'][j] == bf['thumb'][j]
        out['triplet_equal'] += 0 < j < len(a)-1 and a[j-1:j+2] == b[j-1:j+2]
        if 0 < j < len(a)-1:
            for scale in ('native', 'thumb'):
                out[scale+'_uv_triplet'] += af[scale][j-1:j+2] == bf[scale][j-1:j+2]
    return out


def trial(args, group, gop, case, baseline):
    from collections import Counter
    label, crf, left, right, ids, x, y, marks = case
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [encode(root, 'a', left, x, 20), encode(root, 'b', right, y, crf, gop=gop)]
        decoded = [decode_both(path) for path in paths]
        bits = elementary(paths[1])
        assert bits
        raw = [d[0] for d in decoded]
        assert list(map(len, raw)) == [len(left), len(right)]
        rows, slots = measure(args, paths, raw, root/'forward')
        back, other = measure(args, paths[::-1], raw[::-1], root/'back')
        assert slots == other
        for key in rows.keys()-{'native'}:
            assert rows[key] == reverse(back[key]), (label, crf, key)
    fixed, proposed = rows['rust'], rows['sound']
    assert not fixed & proposed
    observed, alone = {}, {}
    for scale in ('native', 'thumb'):
        a, b = [d[1][scale] for d in decoded]
        observed[scale] = symmetric(args.tool, scale, a, b, fixed | proposed)
        alone[scale] = symmetric(args.tool, scale, a, b, fixed)
        assert all(observed[scale][k] == v for k, v in alone[scale].items())

    # Reveal the source map only for evaluation and the separate visibility run.
    patches = annotation(left, right, ids, marks)
    a, b = list(map(bytes, left)), list(map(bytes, right))
    ca, cb = Counter(a), Counter(b)
    full = {(i,j) for j,i in enumerate(ids)}
    gold = {(i,j) for i,j in full if j not in marks and ca[a[i]] == cb[b[j]] == 1}
    # A wrong-time neighbor could create spurious temporal evidence. Refuse
    # these generated trials if a new matcher introduces any such position.
    assert (fixed | proposed) <= full
    protected = gold & (rows['primary'] - rows['supported'])
    assert protected <= proposed

    def classify(pairs):
        changes = {(i,j) for i,j in pairs if j in marks}
        wrong = {(i,j) for i,j in pairs-changes if a[i] != a[ids[j]]}
        ambiguous = pairs - changes - wrong - gold
        return [len(pairs & gold), len(wrong), len(changes), len(ambiguous),
                sum(i != ids[j] for i,j in ambiguous), sum(i != ids[j] for i,j in changes)]

    out = dict(group=group, case=label, crf=crf, gop=gop, eligible=len(gold), modified=len(marks),
               rust=classify(fixed), sound=classify(proposed), protected=len(protected),
               native=classify(rows['native']), native_reverse=classify(reverse(back['native'])))
    if label == 'shared':
        baseline = ((group, crf, gop), decoded[1], bits)
    if marks:
        assert baseline[0] == (group, crf, gop)
        ctrl = out['paired_control'] = visibility(decoded[1], baseline[1], patches)
        ctrl['bitstream_equal'] = int(baseline[2] == bits)
        assert ctrl['bitstream_equal'] <= ctrl['clip_equal']
    for scale, found in observed.items():
        out[scale+'_review'] = summary = {
            'alone': count(alone[scale], scale, fixed, gold, patches, protected),
            'fixed': count(found, scale, fixed, gold, patches, protected),
            'extra': count(found, scale, proposed, gold, patches, protected),
        }
        if group != 'late':
            assert len(gold)+len(marks) == len(full)
            a, b = [d[1][scale] for d in decoded]
            known = symmetric(args.tool, scale, a, b, full)
            summary['known'] = count(known, scale, full, gold, patches, protected)
    return out, baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff', 'tool'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=['prior','late','new','single','extra'])
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    baseline = None
    generate = {'prior': series, 'late': series, 'new': held_out, 'single': singles,
                'extra': independent}[args.group]
    for group, gop, case in generate():
        if group == args.group:
            result, baseline = trial(args, group, gop, case, baseline)
            print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
