#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated long-gap controls for the installed C API and existing recovery modes."""
import argparse
import ctypes as c
import json
from pathlib import Path
import re
import subprocess
import tempfile

from parity import clip, compare, fixtures, run, video

# The minimal prototype always passes zero. Only the CLI, combined filter and
# public batch function expose the two optional modes.
MODES = {"relock": 1, "file_recovery": 64}
CASES = {"insert_144", "insert_1200", "insert_1200_h264", "startup_600", "unrelated"}


class Pair(c.Structure):
    _fields_ = [(key, c.c_uint32) for key in
                ("reference", "candidate", "distance", "left_step", "right_step", "run")]


def library(path):
    lib = c.CDLL(str(Path(path).resolve(strict=True)))
    lib.framealign_abi_version.restype = c.c_uint32
    assert lib.framealign_abi_version() >> 16 == 1
    batch = lib.framealign_batch_v1
    times = c.POINTER(c.c_int64)
    batch.argtypes = [c.c_char_p, c.c_size_t, c.c_char_p, c.c_size_t, times, times,
                      c.c_uint32, c.POINTER(Pair), c.c_size_t]
    batch.restype = c.c_int32
    return batch


def decode(path):
    # Same packed planes and microsecond clocks as the CLI.
    filters = ("settb=expr=1/1000000,showinfo=checksum=0,split[gray][color];"
               "[gray]scale=32:32:flags=area,format=gray[y];"
               "[color]scale=32:32:flags=area,format=yuv444p,extractplanes=u+v[u][v];"
               "[y][u][v]vstack=inputs=3")
    p = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror", "-i", path,
                        "-vf", filters, "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=90, check=True)
    us = [int(t) for t in re.findall(rb"\bn:\s*\d+\s+pts:\s*(-?\d+)", p.stderr)]
    assert 0 < len(us) <= 2048 and len(p.stdout) == 3072 * len(us)
    return p.stdout, (c.c_int64 * len(us))(*us)


def direct(batch, a, b, flags):
    raw_a, pts_a = a
    raw_b, pts_b = b
    out = (Pair * min(len(pts_a), len(pts_b)))()
    n = batch(raw_a, len(pts_a), raw_b, len(pts_b), pts_a, pts_b, flags, out, len(out))
    assert 0 <= n <= len(out), n
    return [[p.reference, p.candidate, p.distance] for p in out[:n]]


def recovery(args, left, right, mode):
    cli = run([args.core, "--phash", "mean64", "--temporal", "--sadd", "--check-mixes",
               "--recover-overlays", "--" + mode.replace("_", "-"), left, right], ok=(0, 2))
    report = json.loads(cli.stdout)
    ff = run([args.combined, "-nostdin", "-hide_banner", "-nostats", "-xerror",
              "-i", left, "-i", right, "-filter_complex", f"[0:v][1:v]framealign={mode}=1[r][c]",
              "-map", "[r]", "-map", "[c]", "-f", "null", "-"])
    found = re.findall(r"pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+)", ff.stderr)
    assert re.search(r"framealign reference_count=\d+ candidate_count=\d+ matched=\d+", ff.stderr)
    assert [list(map(int, row)) for row in found] == report["pairs"], (mode, left, right)
    return report["pairs"]


def check_prototype_scope(prototype):
    for mode in MODES:
        graph = f"testsrc2=s=128x96:r=1:d=1,split[a][b];[a][b]framealign={mode}=1[x][y]"
        p = subprocess.run([prototype, "-nostdin", "-v", "error", "-filter_complex", graph,
                            "-map", "[x]", "-map", "[y]", "-f", "null", "-"],
                           capture_output=True, timeout=10, text=True)
        if not p.returncode or mode not in p.stderr or "Option not found" not in p.stderr:
            raise RuntimeError(f"Check whether the prototype now supports {mode}: {p.stderr}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prototype", "combined", "core", "library"):
        parser.add_argument(name)
    args = parser.parse_args()
    check_prototype_scope(args.prototype)
    batch = library(args.library)
    pictures = list(clip(120, 1)) + list(clip(1200, 13))
    assert len(set(pictures)) == len(pictures)
    print("case,direction,mode,truth,correct,missing,wrong")
    with tempfile.TemporaryDirectory() as folder:
        for name, a, b, ar, br, lossy in fixtures():
            if name not in CASES:
                continue
            x, y = Path(folder) / f"{name}-a.mkv", Path(folder) / f"{name}-b.mkv"
            video(x, [pictures[i] for i in a], ar)
            video(y, [pictures[i] for i in b], br, lossy)
            data = {x: decode(x), y: decode(y)}
            for direction, left, right, ids, other in (("ab", x, y, a, b), ("ba", y, x, b, a)):
                positions = {v: i for i, v in enumerate(other)}
                truth = {(i, positions[v]) for i, v in enumerate(ids) if v in positions}
                for mode, flags in (("ordinary", 0), *MODES.items()):
                    rows = (compare(args, left, right) if not flags else
                            recovery(args, left, right, mode))
                    assert rows == direct(batch, data[left], data[right], flags), (name, direction, mode)
                    actual = {(i, j) for i, j, _ in rows}
                    assert len(rows) == len(actual)
                    hit, missed, wrong = len(actual & truth), len(truth - actual), len(actual - truth)
                    print(f"{name},{direction},{mode},{len(truth)},{hit},{missed},{wrong}", flush=True)
                    assert not wrong, (name, direction, mode)
                    if flags:
                        assert not missed, (name, direction, mode)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    main()
