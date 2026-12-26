#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure generated picture identities across four clients plus two positional controls."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from check_recovery import MODES, clip, compare, decode, direct, library, prototype, recovery, video
from test_bridge import W, H
from parity import run


def cases():
    ids = list(range(120))
    gap = list(range(120, 300))
    other = list(range(300, 420))
    # Source identities are assigned before either side is encoded.
    yield "identity", ids, ids, "25", "25", False
    yield "dual_edits", ids[:40] + gap + ids[40:], ids[:80] + other + ids[80:], "30", "30", False
    yield "cut_insert", ids, ids[:48] + gap + ids[48:], "25", "25", False
    yield "cut_lossy", ids, ids[:48] + gap + ids[48:], "25", "25", True
    yield "two_cuts_lossy", ids, ids[:32] + gap + ids[32:88] + other + ids[88:], "25", "25", True
    yield "lead_crop", ids, gap + ids[11:-8], "25", "25", False
    yield "short_tail", ids, ids[:-3] + gap + ids[-3:], "25", "25", False
    yield "flat", [420] * 24, [420] * 24, "25", "25", False
    yield "still", [10] * 24, [10] * 24, "25", "25", False
    yield "hold", ids, ids[:40] + [39] * 180 + ids[40:], "30", "30", False
    yield "hold_lossy", ids, ids[:40] + [39] * 180 + ids[40:], "30", "30", True
    yield "replay", ids, ids[:64] + gap + ids[32:], "25", "25", False
    yield "replay_lossy", ids, ids[:64] + gap + ids[32:], "25", "25", True
    yield "loop", ids[:12] * 8, ids[3:12] + ids[:12] * 8, "25", "25", False
    yield "loop_lossy", ids[:12] * 8, ids[3:12] + ids[:12] * 8, "25", "25", True
    yield "disjoint", ids, other, "25", "25", False
    yield "disjoint_lossy", ids, other, "25", "25", True
    yield "interleaved", ids[::2], ids[1::2], "25", "25", True
    yield "rate_24_25", ids, [i * 24 // 25 for i in range(125)], "24", "25", False
    yield "rate_24_30", ids[:96], [i * 4 // 5 for i in ids], "24", "30", True
    yield "rate_23976_29970", ids[:96], [i * 4 // 5 for i in ids], "24000/1001", "30000/1001", False
    yield "rate_25_50", ids[::2], ids, "25", "50", False
    yield "rate_29970_59940", ids[::2], ids, "30000/1001", "60000/1001", True
    yield "rate_gap", ids[::2], gap + ids, "25", "50", False
    yield "vfr_drop", ids, ids[:44] + ids[45:], "25", "vfr", False


def write_video(path, pictures, rate, lossy):
    if rate != "vfr":
        return video(path, pictures, rate, lossy)
    # Add a 40 ms hold every third frame and a 2 s discontinuity at frame 60.
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-s",
                    f"{W}x{H}", "-pix_fmt", "yuv420p", "-r", "25", "-i", "-",
                    "-vf", "setpts='N+floor(N/3)+50*gte(N,60)'", "-c:v", "ffv1", "-threads", "2",
                    "-fps_mode", "passthrough", path], input=b"".join(pictures), check=True, timeout=90)


def score(ids, other, pairs):
    a, b = Counter(ids), Counter(other)
    target = {(i, other.index(k)) for i, k in enumerate(ids) if a[k] == b[k] == 1}
    actual = set(pairs)
    assert len(actual) == len(pairs)
    wrong = sum(ids[i] != other[j] for i, j in actual)
    hit = len(actual & target)
    ambiguous = len(actual) - hit - wrong
    return len(target), hit, len(target) - hit, wrong, ambiguous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("prototype", "combined", "core", "library"):
        parser.add_argument(field)
    parser.add_argument("--guard", action="store_true",
                        help="Also check the guarded file profile with the matching CLI, C API and prototype")
    args = parser.parse_args()
    args.prototype = Path(args.prototype).resolve(strict=True)
    batch = library(args.library)
    media = list(clip(120, 7)) + list(clip(180, 22)) + list(clip(120, 43))
    media.append(bytes([16]) * (W * H) + bytes([128]) * (W * H // 2))
    assert len(set(media)) == len(media) == 421
    log = csv.writer(sys.stdout, lineterminator="\n")
    log.writerow(["case", "direction", "mode", "reference", "candidate", "returned",
                  "unique_truth", "correct", "missing", "wrong", "ambiguous"])
    with tempfile.TemporaryDirectory() as folder:
        for name, a, b, ar, br, lossy in cases():
            x, y = Path(folder) / f"{name}-a.mkv", Path(folder) / f"{name}-b.mkv"
            write_video(x, [media[i] for i in a], ar, False)
            write_video(y, [media[i] for i in b], br, lossy)
            data = {x: decode(x), y: decode(y)}
            if br == "vfr":
                assert list(data[y][1]) == [40000 * (n + n // 3 + 50 * (n >= 60)) for n in range(len(b))]
            for direction, left, right, ids, other in (("ab", x, y, a, b), ("ba", y, x, b, a)):
                ta, tb = data[left][1], data[right][1]
                assert len(ta) == len(ids) and len(tb) == len(other)
                tb_index = {t: i for i, t in enumerate(tb)}
                assert len(tb_index) == len(tb)
                controls = {"index": [(i, i) for i in range(min(len(ids), len(other)))],
                            "equal_pts": [(i, tb_index[t]) for i, t in enumerate(ta) if t in tb_index]}
                for mode, flags in ((None, 0), *MODES.items()):
                    expected = (recovery(args, left, right, mode) if mode else compare(args, left, right))
                    rows = prototype(args.prototype, left, right, mode, clocks=(ta, tb))
                    assert rows == expected == direct(batch, data[left], data[right], flags), (
                        name, direction, mode)
                    controls[mode or "ordinary"] = [(i, j) for i, j, _ in rows]
                if args.guard:
                    # The installed combined executable may predate the distant replay check.
                    cli = run([args.core, "--phash", "mean64", "--temporal", "--sadd",
                               "--check-mixes", "--recover-overlays", "--file-recovery",
                               "--guard-replays", left, right], ok=(0, 2))
                    rows = prototype(args.prototype, left, right, "file_recovery",
                                     clocks=(ta, tb), guard=True)
                    expected = direct(batch, data[left], data[right], MODES["file_recovery"] | 16)
                    assert rows == json.loads(cli.stdout)["pairs"] == expected, (name, direction)
                    controls["guarded_file"] = [(i, j) for i, j, _ in rows]
                for mode, pairs in controls.items():
                    result = score(ids, other, pairs)
                    log.writerow([name, direction, mode, len(ids), len(other), len(pairs), *result])
                    if mode not in {"index", "equal_pts"}:
                        assert not result[3], (name, direction, mode, result)
                    if mode == "guarded_file":
                        assert not any(result[2:]), (name, direction, result)
                sys.stdout.flush()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    main()
