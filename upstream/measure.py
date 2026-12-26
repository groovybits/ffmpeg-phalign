#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Measure one FFmpeg process per case, including startup and synthetic generation."""
import argparse
import os
import select
import subprocess
import sys
import tempfile
import time


def measure(binary, geometry, count, expect_limit):
    # Two independent sources. A split would share the underlying picture buffers.
    src = f"testsrc2=s={geometry}:r=30,trim=end_frame={count}"
    graph = (f"{src}[a];{src}[b];[a][b]framealign[x][y];"
             "[x]metadata=print:key=lavfi.framealign.pair:file=-:direct=1[out]")
    cmd = [binary, "-v", "error", "-filter_complex_threads", "1",
           "-filter_complex", graph, "-map", "[out]", "-map", "[y]", "-f", "null", "-"]
    with tempfile.TemporaryFile() as errors:
        start = time.perf_counter()
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors) as proc:
            if not select.select([proc.stdout], [], [], 120)[0]:
                proc.kill()
                raise TimeoutError(geometry)
            first = proc.stdout.readline()
            first_ms = (time.perf_counter() - start) * 1000 if first else None
            data = first + proc.stdout.read()
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        elapsed_ms = (time.perf_counter() - start) * 1000
        errors.seek(0)
        log = errors.read().decode(errors="replace")
    rows = data.count(b"lavfi.framealign.pair=")
    if expect_limit:
        if not proc.returncode or "Batch limit exceeded" not in log or rows:
            raise RuntimeError((geometry, count, rows, log))
    elif proc.returncode or rows != count:
        raise RuntimeError((geometry, count, rows, log))
    rss = usage.ru_maxrss / (1024 ** 2 if sys.platform == "darwin" else 1024)
    latency = "-" if first_ms is None else f"{first_ms:.1f}"
    print(f"{geometry},{count},{rows},{latency},{elapsed_ms:.1f},{rss:.1f}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg")
    args = parser.parse_args()
    print("geometry,frames_per_side,pairs,first_row_ms,wall_ms,peak_rss_MiB")
    for w, h in [(640, 360), (1280, 720), (1920, 1080), (3840, 2160)]:
        count = min(2048, 268435456 // (2 * w * h))
        measure(args.ffmpeg, f"{w}x{h}", count, False)
        measure(args.ffmpeg, f"{w}x{h}", count + 1, True)


if __name__ == "__main__":
    main()
