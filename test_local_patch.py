"""Find offset anchors from moving patches on nearly static backgrounds.

Place beside test_context.py, test_detail.py and test_paired_zoom.py.
Run python3 -B test_local_patch.py new-patch-results.json
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import test_context as fixture
from test_detail import COUNT, W, H
from test_paired_zoom import encode


# Fixed on the original ticks before generating the orbit scene.
PROFILES = {'pilot': (0.70, 0.06, 0.08), 'candidate': (0.70, 0.03, 0.10)}


def orbit():
    """A rotating asymmetric pattern traverses a curved path on static paper."""
    y, x = np.indices((H, W), dtype=np.float64)
    paper = 112 + 29*np.cos((x-y)/17) + 19*np.sin(y/14) + 11*np.cos(x/6)
    cb = 126 + 16*np.sin(x/19)
    cr = 126 + 14*np.cos(y/16)
    frames = []
    for t in range(COUNT):
        u = x - (W/2 + 75*np.cos(t*.065))
        v = y - (H/2 + 42*np.sin(t*.065))
        s, c = np.sin(.17*t), np.cos(.17*t)
        a, b = c*u + s*v, c*v - s*u
        patch = np.exp(-(a/18)**2-(b/11)**2)
        pattern = 62*np.sin(.53*a) + 36*np.cos(.65*b+.014*a*b) + 19
        luma = paper + patch*pattern
        flat = np.concatenate([luma.ravel(), cb[::2, ::2].ravel(), cr[::2, ::2].ravel()])
        frames.append(flat.round().clip(16, 235).astype(np.uint8))
    return np.array(frames)


def decode(path, count):
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-filter_threads', '1',
           '-i', path, '-an', '-threads', '1', '-f', 'rawvideo']
    raw = subprocess.check_output([*cmd, '-pix_fmt', 'yuv420p', '-'], timeout=30)
    luma = np.frombuffer(raw, np.uint8).reshape(count, W*H*3//2)[:, :W*H]
    detail = luma.reshape(count, H//2, 2, W//2, 2).mean(axis=(2, 4), dtype=np.float32)
    # Use the same gray conversion as the existing compact CLI feature path.
    gray = subprocess.check_output([*cmd, '-vf', 'scale=32:32:flags=area,format=gray', '-'], timeout=30)
    return {'128x72': detail.reshape(count, -1),
            '32x32': np.frombuffer(gray, np.uint8).reshape(count, 1024).astype(np.float32)}


def proposals(first, second):
    # No frame numbers, source labels, timestamps or offset hints are supplied.
    a = first - first.mean(axis=0)
    b = second - second.mean(axis=0)
    active = (a.std(axis=0) > 4) | (b.std(axis=0) > 4)
    if not active.any() or min(len(a), len(b)) < 3:
        return {}

    def normalize(values):
        rows = values[:, active].astype(np.float64)
        return rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1)

    x, y = normalize(a), normalize(b)
    similarity = x @ y.T
    reverse = similarity.argmax(axis=0)
    choices = {}
    for i, j in enumerate(similarity.argmax(axis=1)):
        j = int(j)
        if reverse[j] != i or not 0 < i < len(x)-1 or not 0 < j < len(y)-1:
            continue
        best = similarity[i, j]
        rival = max(np.partition(similarity[:, j], -2)[-2], np.partition(similarity[i], -2)[-2])
        motion = (x[i+1] - x[i-1] + y[j+1] - y[j-1])/4
        energy = motion @ motion
        if energy > 1e-6:
            choices[i, j] = (best, best-rival, abs((y[j]-x[i]) @ motion)/energy)
    return choices


def anchors(choices, thresholds):
    score, lead, lag = thresholds
    good = {(i, j) for (i, j), (s, m, d) in choices.items() if s >= score and m >= lead and d <= lag}
    return {(i, j) for i, j in good
            if sum((i+n, j+n) in good for n in (-3, -2, -1, 1, 2, 3)) >= 2}


def score(matches, truth, labels):
    wrong = matches-truth
    return dict(correct=len(matches & truth), missed=len(truth-matches),
                wrong=len(wrong), wrong_pairs=sorted(wrong),
                accepted_blends=sum(labels[j] is None for i, j in wrong),
                offsets=dict(sorted(Counter(i-j for i, j in matches).items())))


def run(folder):
    for scene, frames in [('ticks', fixture.render(True)), ('orbit', orbit())]:
        index = {f.tobytes(): i for i, f in enumerate(frames)}
        assert len(index) == len(frames)
        ref = folder/f'{scene}.mkv'
        encode(ref, frames)
        full = decode(ref, len(frames))
        for case, left, right, labels in fixture.scenarios(frames):
            by_id = {index[f.tobytes()]: i for i, f in enumerate(left)}
            assert [index.get(f.tobytes()) for f in right] == labels
            counts = Counter(labels)
            truth = {(by_id[key], j) for j, key in enumerate(labels)
                     if key in by_id and counts[key] == 1}
            if left is frames:
                a = full
            else:
                path = folder/f'{scene}-{case}-ref.mkv'
                encode(path, left)
                a = decode(path, len(left))
            for crf in (25, 36, 43):
                path = folder/f'{scene}-{case}-{crf}.mkv'
                encode(path, right, crf)
                b = decode(path, len(right))
                row = dict(scene=scene, case=case, crf=crf, eligible=len(truth))
                for grid in a:
                    forward = proposals(a[grid], b[grid])
                    reverse = proposals(b[grid], a[grid])
                    row[grid] = {}
                    for name, thresholds in PROFILES.items():
                        matches = anchors(forward, thresholds)
                        assert matches == {(j, i) for i, j in anchors(reverse, thresholds)}
                        row[grid][name] = score(matches, truth, labels)
                print(scene, case, crf, len(truth),
                      [(v['correct'], v['wrong']) for v in row['128x72'].values()], flush=True)
                yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output file')
    with TemporaryDirectory(dir=args.output.parent) as folder:
        rows = list(run(Path(folder)))
    assert len(rows) == 48
    result = dict(profiles=PROFILES, reverse_verified=True,
                  ffmpeg=subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0],
                  rows=rows)
    with args.output.open('x') as file:
        json.dump(result, file, indent=2)
        file.write('\n')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
