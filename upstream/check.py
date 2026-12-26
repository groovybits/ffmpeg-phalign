#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generated, local-only checks for the minimal FFmpeg framealign filter."""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

SRC = "testsrc2=s=128x96:r=4:d=3"
DROP = "select='not(eq(n,5))',setpts=N"
NOPTS = -(1 << 63)


def run(ffmpeg, graph, *options, error=None):
    cmd = [ffmpeg, "-hide_banner", "-v", "error", "-nostdin", "-filter_complex",
           graph, *options]
    proc = subprocess.run(cmd, capture_output=True, timeout=30)
    if error:
        assert proc.returncode and error in proc.stderr.decode(), proc.stderr
    elif proc.returncode:
        raise RuntimeError(proc.stderr.decode())
    return proc.stdout


def check_pictures(ffmpeg, folder):
    # An independent oracle. Take every original picture except zero-based 5.
    raw = run(ffmpeg, SRC + "[v]", "-map", "[v]", "-f", "rawvideo", "-")
    step = 128 * 96 * 3 // 2
    assert len(raw) == 12 * step
    expected = raw[:5 * step] + raw[6 * step:]
    for order in ("[a][b]", "[b][a]"):
        for limits in ((11, 11), (2, 11), (11, 3), (1, 3)):
            graph = (f"{SRC},split[a][s];[s]{DROP}[b];{order}framealign[x][y];"
                     f"[x]trim=end_frame={limits[0]}[o];[y]trim=end_frame={limits[1]}[p]")
            paths = [folder / "a.raw", folder / "b.raw"]
            run(ffmpeg, graph, "-y", "-map", "[o]", "-f", "rawvideo", str(paths[0]),
                "-map", "[p]", "-f", "rawvideo", str(paths[1]))
            for path, n in zip(paths, limits):
                assert path.read_bytes() == expected[:n * step], (order, limits, path)
    print("Both input orders, original picture bytes and independent output trims passed")


def metadata(ffmpeg, transform, src=SRC, error=None):
    graph = (f"{src},split[a][s];[s]{transform}[b];[a][b]framealign[x][y];"
             "[y]metadata=print:file=-[p]")
    text = run(ffmpeg, graph, "-map", "[x]", "-map", "[p]", "-f", "null", "-",
               error=error).decode()
    rows = []
    for block in text.split("frame:")[1:]:
        first, *attrs = block.splitlines()
        assert int(re.search(r"pts:\s*(-?\d+)", first)[1]) == len(rows)
        fields = dict(line.removeprefix("lavfi.framealign.").split("=", 1) for line in attrs)
        assert int(fields["pair"]) == len(rows)
        rows.append(fields)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg")
    args = parser.parse_args()
    ff = args.ffmpeg
    with tempfile.TemporaryDirectory() as folder:
        check_pictures(ff, Path(folder))

    rows = metadata(ff, DROP)
    assert len(rows) == 11
    for i, row in enumerate(rows):
        j = i + (i >= 5)
        assert int(row["pairs"]) == 11 and int(row["distance"]) == 0
        for side, idx, count in (("reference", j, 12), ("candidate", i, 11)):
            assert int(row[side]) == idx and int(row[side + "_count"]) == count
            assert int(row[side + "_us"]) == idx * 250000
            assert int(row[side + "_pts"]) == idx
            assert int(row[side + "_duration"]) == 1
            assert row[side + "_time_base"] == "1/4"
    for expression, pts in [("NAN", lambda i: NOPTS), ("PTS-6", lambda i: i - 6),
                            ("0", lambda i: 0), ("-PTS", lambda i: -i)]:
        rows = metadata(ff, "setpts=" + expression)
        assert len(rows) == 12
        for i, row in enumerate(rows):
            expected = pts(i)
            assert int(row["candidate_pts"]) == expected
            assert int(row["candidate_us"]) == (NOPTS if expected == NOPTS else expected * 250000)

    rows = metadata(ff, "settb=1/1000,setpts=PTS+10")
    assert rows[2]["candidate_time_base"] == "1/1000"
    assert rows[2]["candidate_pts"] == "510" and rows[2]["candidate_us"] == "510000"
    assert rows[2]["candidate_duration"] == "250"
    rows = metadata(ff, "metadata=add:key=lavfi.framealign.old:value=gone,"
                    "metadata=add:key=keep:value=ok")
    assert rows and all(row.get("keep") == "ok" and "old" not in row for row in rows)
    print("Pair metadata, clock evidence, stale field removal and unrelated metadata passed")

    assert not metadata(ff, "null", "color=s=128x96:r=4:d=3")
    assert not metadata(ff, "trim=end_frame=0")
    assert not metadata(ff, "setparams=range=full", error="limited-range yuv420p")
    assert not metadata(ff, "null", "testsrc2=s=32x32:r=30,trim=end_frame=2049",
                        error="Batch limit exceeded")
    print("Flat pictures, empty input, full range rejection and frame cap passed")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    main()
