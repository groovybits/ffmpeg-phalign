# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fixed-budget picture search with and without audio. No changes to scored output."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from sound_hints import suggests


def sources(scene):
    """Two new motion paths and textures. The six-picture pause has no unique position."""
    from test_replays import moving
    frames = moving(9173 + scene, 96)
    for n in range(16, 80):
        frames[n] = frames[15]
        y = frames[n, :256*144].reshape(144, 256)
        x = 28 + 3*(n-16)
        if scene == 0:
            y[48:52, x:x+4] = 231
            y[52:56, x:x+4] = 19
        elif scene == 2:
            # Held back for the audio consistency rule. Diagonal travel, new texture.
            row = 28 + n
            col = 211 - 2*(n-16)
            y[row:row+5, col:col+5] = 232
            y[row+5:row+8, col+3:col+8] = 21
        else:
            row = 66 + round(12*np.sin(n/8))
            y[row:row+3, x:x+7] = 25
            y[row+3:row+6, x+2:x+5] = 220
    frames[57:63] = frames[57]
    assert len(set(map(bytes, frames))) == 91
    return frames


def cases(scene):
    rng = np.random.default_rng(7765 + scene)
    pcm = rng.integers(-11000, 11000, (96, 1600))
    base = list(range(96))
    splice = base[:30] + base[38:]
    joined = pcm[splice]
    loop = np.tile(pcm[:4], (24, 1))
    yield 'clean', base, pcm, pcm
    yield 'joint', splice, pcm, joined
    yield 'video_cut', splice, pcm, pcm
    yield 'audio_cut', base, pcm, joined
    yield 'shift', base, pcm, np.vstack([np.zeros_like(pcm[:3]), pcm])
    yield 'mute', splice, pcm, 0*pcm
    yield 'loop', splice, loop, loop
    yield 'replace', splice, pcm, rng.integers(-11000, 11000, pcm.shape)
    yield 'hold', base[:30] + [29]*4 + base[30:], pcm, pcm
    yield 'ticker', splice, pcm, joined
    if scene == 2:
        # The audio offset is correct outside the hole but changes twelve pictures early or late.
        for label, cut in [('early', 18), ('late', 42)]:
            yield label, splice, pcm, pcm[base[:cut] + base[cut+8:]]


def encode(folder, name, frames, pcm, crf, *, gop=None):
    from test_audioalign import wav, run
    path = folder/(name+'.mkv')
    audio = wav(folder/(name+'.wav'), pcm.ravel())
    run(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-s', '256x144', '-pix_fmt',
         'yuv420p', '-r', '30', '-i', '-', '-i', audio, '-map', '0:v', '-map', '1:a',
         '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast', '-crf', str(crf),
         *([] if gop is None else ['-g', str(gop), '-sc_threshold', '0']),
         '-c:a', 'pcm_s16le', path], frames.tobytes())
    return path


def features(raw):
    # Each descriptor needs only the current luma plane and two neighbors per side.
    y = np.frombuffer(b''.join(raw), np.uint8).reshape(len(raw), -1)[:, :256*144]
    y = y.reshape(-1, 144, 256).astype(np.float32)
    result = []
    for n, center in enumerate(y):
        delta = center - np.median(y[max(0, n-2):n+3], axis=0)
        energy = (delta*delta).reshape(18, 8, 32, 8).sum((1, 3))
        row, col = np.unravel_index(energy.argmax(), energy.shape)
        r, c = np.clip(row-1, 0, 15)*8, np.clip(col-1, 0, 29)*8
        result.append((center, delta, (slice(r, r+24), slice(c, c+24))))
    return result


def similarity(x, y):
    # Each side selects its strongest 3 by 3 group of eight-pixel tiles independently.
    scores = []
    for box in (x[2], y[2]):
        u, v = x[1][box], y[1][box]
        uu, vv = (u*u).sum(), (v*v).sum()
        if min(uu, vv) < 24*24*25:
            return -1.
        scores.append(float((u*v).sum()/np.sqrt(uu*vv)))
    return min(scores)


def visual(a, b, i, j):
    if min(i, j, len(a)-1-i, len(b)-1-j) < 2:
        return False
    # Reject a strong residual elsewhere, for example an added ticker.
    error = np.abs(a[i][0]-b[j][0]).reshape(18, 8, 32, 8).mean((1, 3))
    if error.max() > 24:
        return False
    center = similarity(a[i], b[j])
    if center < .80:
        return False
    return all(max(similarity(a[i+d], b[j]), similarity(a[i], b[j+d])) <= center-.12
               for d in (-2, -1, 1, 2))


def corroborated(i, j, anchors, times, other, sound):
    # Require video locks on each side that see the same change in audio delay.
    before = [(p, q) for p, q in anchors if 0 < i-p <= 64 and 0 < j-q <= 64]
    after = [(p, q) for p, q in anchors if 0 < p-i <= 64 and 0 < q-j <= 64]
    if not before or not after:
        return False
    edges = before[-1], after[0]
    offsets = {q-p for p, q in edges}
    return len(offsets) == 2 and j-i in offsets and all(
        suggests(times[p], other[q], sound) for p, q in edges)


def choices(pts, fixed, hints, sound, confirm):
    # Each free row has one slot per strategy in the same order-preserving search band.
    # If audio offers no unique alternative, keep the video prediction, including ties.
    result = [set() for _ in range(3 if confirm else 2)]
    times, other = pts
    anchors = sorted(fixed)
    for i, t in enumerate(times):
        if any(p == i for p, q in anchors):
            continue
        low = max([0, i-64] + [q+1 for p, q in anchors if p < i])
        high = min([len(other), i+65] + [q for p, q in anchors if p > i])
        if high <= low:
            continue
        nearby = [(abs(p-i), q-p) for p, q in anchors if abs(p-i) <= 64]
        offset = min(nearby)[1] if nearby else 0
        band = range(low, high)
        first = min(band, key=lambda j: ((i, j) not in hints, abs(j-i-offset), j))
        possible = [j for j in band if suggests(t, other[j], sound)]
        result[0].add((i, first))
        proposed = possible[0] if len(possible) == 1 else first
        result[1].add((i, proposed))
        if confirm:
            change = proposed != first and corroborated(i, proposed, anchors, times, other, sound)
            result[2].add((i, proposed if change else first))
    assert len(set(map(len, result))) == 1
    return result


def reverse(pairs):
    return {(j, i) for i, j in pairs}


def measure(args, paths, raw, dest, strategies):
    from test_audioalign import FLAGS, run
    from test_gap_trace import check_filter
    from test_parity import filters
    flags = [*FLAGS, '--guard-replays', '--guard-chroma', '--scenes', '--trace-gaps']
    report = json.loads(run([args.cli, *flags, *paths], allowed=(0, 2)).stdout)
    pts = [report[k+'_timing']['pts_us'] for k in ('left', 'right')]
    assert pts == [[round(i*1000/30)*1000 for i in range(len(v))] for v in raw]
    check_filter(args.ff, paths, report, raw, dest, True)
    native, _ = filters(args.ff, 'phalign=window=32:sadd=1', *paths)
    sound = json.loads(run([args.cli, '--audio-fingerprints', *paths]).stdout)
    assert sound['scored'] is False
    fixed = {(i, j) for i, j, _ in report['pairs']}
    hints = {(i, j) for i, j, *_ in report['gap_hints']['rows']}
    anchors = sound['anchors_us']
    confirm = "supported" in strategies
    fwd = choices(pts, fixed, hints, anchors, confirm)
    rev = choices(pts[::-1], reverse(fixed), reverse(hints), reverse(anchors), confirm)
    a, b = map(features, raw)
    rows = dict(rust=fixed, native={(i, j) for i, j, _ in native})
    for name, left, right in zip(strategies, fwd, rev, strict=True):
        # Run both directions under the same ceiling, then require reciprocal support.
        good = {(i, j) for i, j in left if visual(a, b, i, j)}
        back = {(j, i) for i, j in right if visual(b, a, i, j)}
        rows[name+'_raw'] = left & reverse(right)
        mutual = good & back
        rows[name] = {(i, j) for i, j in mutual if all((p-i)*(q-j) > 0
                      for p, q in mutual | fixed if (i, j) != (p, q))}
    return rows, len(fwd[0])+len(rev[0])


def trial(args, scene, crf, case):
    from test_replays import decode
    name, ids, x, y = case
    strategies = ('video', 'audio', 'supported') if scene == 2 else ('video', 'audio')
    left = sources(scene)
    right = left[ids]
    if name == 'ticker':
        for j, frame in enumerate(right):
            frame[:256*144].reshape(144, 256)[124:132, 8+j:40+j] = 232
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [encode(root, 'a', left, x, 20), encode(root, 'b', right, y, crf)]
        raw = [decode(p) for p in paths]
        assert list(map(len, raw)) == [len(left), len(right)]
        rows, slots = measure(args, paths, raw, root/'f', strategies)
        backward, revslots = measure(args, paths[::-1], raw[::-1], root/'r', strategies)
        assert slots == revslots
        for key in rows:
            assert rows[key] == reverse(backward[key]), (scene, crf, name, key)

    # Only now use the source lineage. Repeats and modified pictures have no unique gold.
    counts = Counter(map(bytes, left))
    occurrences = Counter(ids)
    gold = {(i, j) for j, i in enumerate(ids) if counts[bytes(left[i])] == 1
            and occurrences[i] == 1 and np.array_equal(left[i], right[j])}
    def score(pairs):
        correct = len(pairs & gold)
        wrong = sum(not np.array_equal(left[i], left[ids[j]]) for i, j in pairs)
        return [correct, wrong, len(pairs)-correct-wrong]
    out = dict(scene=scene, crf=crf, case=name, eligible=len(gold), slots=slots)
    for key, pairs in rows.items():
        out[key] = score(pairs)
    for key in strategies:
        together = rows['rust'] | rows[key]
        assert len(together) == len(rows['rust']) + len(rows[key])
        assert not (rows['rust'] & gold) - together
        if name in ('joint', 'video_cut', 'mute', 'loop', 'replace', 'early', 'late'):
            # Number of delivery positions after the cut until the next uniquely correct pair.
            for label, group in [('rust', rows['rust']), (key, together)]:
                out[label+'_delay'] = min((j-30 for i, j in group & gold if j >= 30), default=None)
    out['gained'] = len((rows['audio'] - rows['video']) & gold)
    out['lost'] = len((rows['video'] - rows['audio']) & gold)
    if 'supported' in strategies:
        out['supported_gained'] = len((rows['supported'] - rows['video']) & gold)
        out['supported_lost'] = len((rows['video'] - rows['supported']) & gold)
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('--confirmation', action='store_true',
                        help='Run the held-back diagonal path with the corroboration check')
    options = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(options.research_filter))
    for scene in ((2,) if options.confirmation else (0, 1)):
        for crf in ((31, 37) if options.confirmation else (28, 39)):
            for case in cases(scene):
                print(json.dumps(trial(options, scene, crf, case)), flush=True)
