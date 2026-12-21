# SPDX-License-Identifier: LGPL-2.1-or-later
"""Restore one authored change at a time before compression on changed pairs.

Use the original cache, raw inputs and binaries from the matrix. This re-encode
is a local counterfactual, not a replacement for independent validation footage.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from rendition_matrix import PROFILES, VFR, author, compare, encode, lineage, probe, score, chunks, general
from rendition_report import trials, recover


def check_build(root, tools):
    digest = {key: sha256((tools/key).read_bytes()).hexdigest() for key in ('framealign', 'ffmpeg')}
    assert all(json.loads(path.read_text())['tools'] == digest for path in root.glob('*/*.json'))


def replay(tools, ref, delivery, src, out, ids, edits, tmp, target):
    ab, notes = compare(tools, [ref, delivery], [src, out], tmp)
    ba, reversed_notes = compare(tools, [delivery, ref], [out, src], tmp)
    assert ab == [[j,i,d] for i,j,d in ba]
    assert notes == [[j,i] for i,j in reversed_notes]
    pairs = {(i,j):d for i,j,d in ab}
    return pairs, dict(scores=score(src, out, ids, edits, ab), accepted=target in pairs,
                       distance=pairs.get(target), withheld=list(target) in notes)


def restore(key, target, before, after, sources, args, tmp):
    scale, _, _, name = key
    i, j = target
    settings = VFR if scale == 'time' else PROFILES
    _, ext, rate, gop, change, codec = next(spec for spec in settings if spec[0] == name)
    shape = (1280, 720) if scale == 'high' else (320, 180)
    src, original, ids, edits = recover(key, before, sources, args.cache)
    assert after['decoded'] == before['decoded'] and ids[j] == i and j in edits
    authored = lineage(len(src), change)[1]
    control, dirty = author(src, ids, authored, change, shape)
    clean, remaining = author(src, ids, authored - {j}, change, shape)
    assert dirty == edits and remaining == edits - {j}
    unit = len(src[0])
    x, y = chunks(control, unit), chunks(clean, unit)
    assert [p for p in range(len(x)) if x[p] != y[p]] == [j] and y[j] == src[i]
    timestamps = [83 + round(1000*k/24) for k in ids] if change.startswith('vfr') else None
    ref, delivery = tmp/'ref.mkv', tmp/('restored.' + ext)
    encode(b''.join(src), ref, shape, '24', 'ffv1', 1)
    encode(clean, delivery, shape, rate, codec, gop, timestamps)
    info = probe(delivery, rate, len(ids), shape, timestamps)
    decoded = general('-i', delivery, '-map', '0:v:0', '-threads', '1', '-fps_mode', 'passthrough',
                      '-f', 'rawvideo', '-pix_fmt', 'yuv420p', 'pipe:1')
    out = chunks(decoded, unit)
    assert len(out) == len(ids)
    if ext != 'mkv':
        delivery = tmp/'decoded.mkv'
        encode(decoded, delivery, shape, rate, 'ffv1', 1)
    a, left = replay(args.control_tools, ref, delivery, src, out, ids, remaining, tmp, target)
    b, right = replay(args.new_tools, ref, delivery, src, out, ids, remaining, tmp, target)
    change = {}
    for changed, good, bad in ((a.keys()-b.keys(), 'lost_correct', 'removed_ineligible'),
                               (b.keys()-a.keys(), 'gained_correct', 'added_ineligible')):
        change[good] = score(src, out, ids, remaining, [(k,m,0) for k,m in changed])['correct']
        change[bad] = len(changed) - change[good]
    result = dict(change=change, profile=name, resolution=list(shape), reference=i, delivered=j,
                  control=left, candidate=right, identical_maps=a == b,
                  eligible=bool(score(src, out, ids, remaining, [(i,j,0)])['correct']),
                  originally_withheld=[i,j] in after['withheld'],
                  same_keyframes=before['delivered']['keys'] == info['keys'],
                  same_picture_types=before['delivered']['types'] == info['types'],
                  changed_decoded_frames=sum(old != new for old, new in zip(original, out)),
                  changed_decoded_bytes=int(np.count_nonzero(
                      np.frombuffer(original[j], 'u1') != np.frombuffer(out[j], 'u1'))))
    result['restored'] = (result['eligible'] and left['accepted'] and right['accepted']
                          and result['changed_decoded_bytes'] > 0)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('control', 'candidate', 'control_tools', 'new_tools', 'cache', 'small', 'high'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--targets', type=Path,
                        help='Also test removals from this earlier build, even if now accepted')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    os.umask(0o077)
    base, test = trials(args.control), trials(args.candidate)
    previous = trials(args.targets) if args.targets else {}
    assert base and test
    if previous:
        assert base.keys() == previous.keys() and test.keys() <= base.keys()
    else:
        assert base.keys() == test.keys()
    check_build(args.control, args.control_tools)
    check_build(args.candidate, args.new_tools)
    sources = dict(small=args.small, high=args.high)
    totals = Counter(removed=0, targeted=0, restored=0)
    cases = []
    for key in sorted(base):
        old = base[key]
        def positions(row):
            return {(i,j) for i,j,d in row['pairs']}
        removed = set()
        if previous:
            assert old['decoded'] == previous[key]['decoded']
            removed = positions(old) - positions(previous[key])
        if key not in test:
            assert not removed, 'Missing targeted delivery'
            continue
        new = test[key]
        assert old['decoded'] == new['decoded']
        removed |= positions(old) - positions(new)
        totals.update(removed=len(removed))
        if not removed or not old['scores']['modified']:
            continue
        _, _, ids, edits = recover(key, old, sources, args.cache)
        for i,j in sorted(removed):
            if ids[j] != i or j not in edits:
                continue
            with TemporaryDirectory(dir=args.cache) as folder:
                item = restore(key, (i,j), old, new, sources, args, Path(folder))
            cases.append(item)
            totals.update(targeted=1, restored=int(item['restored']))
    print(json.dumps(dict(totals=dict(totals), cases=cases), indent=2, sort_keys=True))
    if totals['restored'] != totals['targeted'] or any(
            row['change']['lost_correct'] or row['change']['added_ineligible'] for row in cases):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
