# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check a paired CLI and FFmpeg build on generated color-clock controls.

python3 ticker_edges.py BUILD --baseline BETA5 --output ticker.json
BUILD and optional BETA5 contain framealign and ffmpeg executables.
Requires NumPy and a separate ffmpeg with libx264 on PATH. Place this script
in benchmark/experiments/beta6 or add benchmark to PYTHONPATH.
"""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

if (Path(__file__).resolve().parents[2] / "compare.py").is_file():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import compare


def ticks():
    """Regenerate the demo's 80 source ticks. Luma repeats, chroma advances."""
    rng = random.Random(1239)
    rows = [b"".join(bytes([rng.randrange(49, 186)]) * 8 for _ in range(32)) * 2
            for _ in range(18)]
    for tick in range(80):
        k = tick // 2
        body = b"".join(rows[((j + k) // 8) % 18][2*k:2*k+256] for j in range(104))
        y = body + bytes([120]) * (40 * 256)
        uv = b""
        for background, ink in ((98, 202), (178, 55)):
            strip = bytes(ink if (x - 3*tick) % 128 < 11 else background
                          for x in range(128))
            uv += bytes([background]) * (52 * 128) + strip * 20
        yield y + uv


# The compressed controls reproduce the original test_chroma_guard.py generators.
def pennant(planes, speed):
    """Luma changes every two ticks. A moving color pennant changes every tick."""
    y, x = np.indices((144, 256))
    v, u = np.indices((72, 128))
    field = np.random.default_rng(9473).integers(0, 147, (18, 32))
    frames = []
    for tick in range(128):
        k = tick//2
        lum = 47 + field[(y+3*k)//8 % 18, (x-2*k)//8 % 32]
        lum[y < 64] = 126
        flag = (abs(v-15) < 14) & ((u-speed*tick) % 128 < 21-abs(v-15))
        cb = np.where(flag, 208, 65) if planes != 'cr' else np.full_like(u, 128)
        cr = np.where(flag, 52, 193) if planes != 'cb' else np.full_like(u, 128)
        frames.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    src = np.asarray(frames, dtype='u1')
    assert len(set(map(bytes, src))) == len(src)
    assert np.array_equal(src[::2, :256*144], src[1::2, :256*144])
    return src


def vertical(planes):
    """A vertical crawl in a quiet panel with a one-sample registration error."""
    y, x = np.indices((144, 256))
    v, u = np.indices((72, 128))
    field = np.random.default_rng(7493).integers(0, 147, (18, 32))
    frames = []
    for k in range(64):
        lum = 47 + field[(y+3*k)//8 % 18, (x-2*k)//8 % 32]
        lum[x < 128] = 126
        flag = (abs(u-25) < 14) & ((v-2*k) % 72 < 21-abs(u-25))
        cb = np.where(flag, 208, 65) if planes != 'cr' else np.full_like(u, 128)
        cr = np.where(flag, 52, 193) if planes != 'cb' else np.full_like(u, 128)
        frames.append(np.concatenate([p.ravel() for p in (lum, cb, cr)]))
    src = np.asarray(frames, dtype='u1')
    shifted = src.copy()
    uv = shifted[:, 256*144:].reshape(64, 2, 72, 128)
    uv[:] = np.roll(uv, 1, axis=-2)
    return src, shifted


def controls():
    even, odd = list(range(0, 128, 2)), list(range(1, 128, 2))
    for planes in ('cb', 'cr', 'both'):
        name = 'pennant_' + planes
        vertical_src, vertical_shifted = vertical(planes)
        fast = pennant(planes, 3)
        slow = pennant(planes, 1)
        # Same timestamps. Move only the chroma samples by 1/2 or 1 sample.
        # For this periodic pattern the full shift exactly mimics a later tick.
        full = slow[::2].copy()
        uv = full[:, 256*144:].reshape(64, 2, 72, 128)
        uv[:] = np.roll(uv, 1, axis=-1)
        assert np.array_equal(full, slow[1::2])
        half = ((slow[::2].astype('u2') + full + 1)//2).astype('u1')
        for q in (28, 39):
            yield name, 'odd', q, fast[::2], fast[1::2], even, odd
            yield name, 'clean', q, fast[::2], fast[::2], even, even
            yield name, 'half_sample', q, slow[::2], half, even, even
            yield name, 'one_sample', q, slow[::2], full, even, even
            ids = list(range(64))
            yield name, 'vertical', q, vertical_src, vertical_shifted, ids, ids


def match(build, folder, paths, raw, side):
    pairs = compare.run(build / "framealign", build / "ffmpeg", "regional",
                        paths[::side], raw[::side], folder)
    return {pair[::side] for pair in pairs}


def check(args, name, paths, raw, truth, floor, prior_wrong):
    allowed_wrong = {(2, 2), (37, 37)} if name == "clean_edges" else set()
    forward = None
    for side in (1, -1):
        actual = match(args.build, paths[0].parent, paths, raw, side)
        if args.baseline:
            prior = match(args.baseline, paths[0].parent, paths, raw, side)
            if (prior & truth) - actual or (actual - truth) - prior:
                raise RuntimeError(f"{name} lost good pairs or added wrong pairs")
        else:
            prior = None
        if (actual - truth) - allowed_wrong or len(truth & actual) < floor:
            raise RuntimeError(f"{name} failed the frozen development control")
        if side == 1:
            forward = (actual, prior)
        elif forward != (actual, prior):
            raise RuntimeError(f"{name} mismatched forward and reverse pair maps")
    record = dict(case=name, eligible=len(truth), correct=len(truth & actual),
                  wrong=len(actual - truth), wrong_pairs=sorted(actual - truth))
    if prior is not None:
        if len(prior - truth) != prior_wrong:
            raise RuntimeError(f"{name} unexpected baseline wrong pair count")
        record.update(baseline_correct=len(prior & truth), baseline_wrong=len(prior - truth),
                      lost_correct=len((prior & truth) - actual),
                      added_wrong=len((actual - truth) - prior))
    return record


def lossless(args, folder):
    frames = list(ticks())
    if len(set(frames)) != len(frames):
        raise RuntimeError("Every source tick must have distinct content")
    even, odd = list(range(0, 80, 2)), list(range(1, 80, 2))
    ids = [even, odd, even[:2] + odd[2:-2] + even[-2:]]
    raw = [[frames[i] for i in stream] for stream in ids]
    paths = [folder / name for name in ("even.mkv", "odd.mkv", "clean_edges.mkv")]
    for path, stream in zip(paths, raw):
        subprocess.run([args.build / "ffmpeg", "-v", "error", "-nostdin", "-n",
                        "-f", "rawvideo", "-pixel_format", "yuv420p",
                        "-video_size", "256x144", "-framerate", "30", "-i", "pipe:0",
                        "-c:v", "ffv1", "-threads", "1", path], input=b"".join(stream),
                       check=True, timeout=60)
    for name, a, b, prior_wrong in [("even", 0, 0, 0), ("odd", 1, 1, 0),
                                    ("different_ticks", 0, 1, 4), ("clean_edges", 0, 2, 2)]:
        truth = {(i, j) for i, t in enumerate(ids[a])
                 for j, u in enumerate(ids[b]) if t == u}
        yield check(args, name, [paths[a], paths[b]], [raw[a], raw[b]],
                    truth, len(truth), prior_wrong)


def encode(ffmpeg, path, src, crf):
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-n", "-filter_threads", "1",
                    "-f", "rawvideo", "-s", "256x144", "-pix_fmt", "yuv420p",
                    "-r", "30000/1001", "-i", "-", "-c:v", "libx264", "-crf", str(crf),
                    "-preset", "veryfast", "-threads", "1", "-fps_mode", "passthrough", path],
                   input=src.tobytes(), check=True, timeout=60)
    data = subprocess.check_output([ffmpeg, "-v", "error", "-nostdin", "-threads", "1",
                                    "-i", path, "-pix_fmt", "yuv420p", "-fps_mode",
                                    "passthrough", "-threads", "1", "-f", "rawvideo", "-"],
                                   timeout=60)
    size = 256 * 144 * 3 // 2
    if len(data) != len(src) * size:
        raise RuntimeError("Unexpected H.264 frame count")
    return [data[i:i + size] for i in range(0, len(data), size)]


def compressed(args, folder):
    # Minimum retained pairs in the Beta 5 control on each CRF 39 re-encode.
    # CRF 28 had all 64 pairs in every same-tick comparison.
    floors = {"clean": (63, 62), "half_sample": (63, 64),
              "one_sample": (64, 64), "vertical": (42, 47)}
    for name, case, q, src, target, left, right in controls():
        label = f"{name}_{case}_{q}"
        with TemporaryDirectory(dir=folder) as tmp:
            paths = [Path(tmp) / "a.mkv", Path(tmp) / "b.mkv"]
            raw = [encode(args.encoder, p, pic, k)
                   for p, pic, k in zip(paths, [src, target], [22, q])]
            truth = {(i, j) for i, t in enumerate(left)
                     for j, u in enumerate(right) if t == u}
            floor = len(truth)
            if q == 39 and truth:
                floor = floors[case][int(name == "pennant_both")]
            yield check(args, label, paths, raw, truth, floor, 0 if truth else 4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--encoder", default="ffmpeg")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        rows = list(lossless(args, Path(tmp)))
        rows.extend(compressed(args, Path(tmp)))
    if len(rows) != 34:
        raise RuntimeError("Expected four lossless and thirty compressed controls")
    report = dict(scope="development", both_orders=True, cli_and_filter=True,
                  compared_baseline=args.baseline is not None, cases=rows)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
