# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify early EOF and one-sided trim with generated FFmpeg graphs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

binary = str(Path(sys.argv[1]).resolve())
source = "testsrc2=s=320x180:r=30"


def check(case):
    a, b, left, right, expected = case
    graph = f"{a}[a];{b}[b];[a][b]phalign=log=0[r][c];[r]{left};[c]{right}"
    try:
        run = subprocess.run([binary, "-hide_banner", "-nostdin", "-loglevel", "error",
                              "-filter_complex_threads", "1", "-filter_complex", graph,
                              "-map", "[p]", "-threads", "1", "-c:v", "rawvideo",
                              "-f", "framecrc", "-"], timeout=10, capture_output=True,
                             text=True)
    except subprocess.TimeoutExpired:
        return False, case, "timeout"
    rows = [line for line in run.stdout.splitlines() if line and not line.startswith("#")]
    return (run.returncode == 0 and len(rows) == expected, case,
            (run.returncode, len(rows), run.stderr[-160:]))


cases = []
for shorter, longer, count in [(source + ":d=1", source, 4),
                               (source + ":d=1,trim=end_frame=0", source, 0),
                               (source + ":d=1", source + ":d=4", 4)]:
    for a, b in [(shorter, longer), (longer, shorter)]:
        cases.append((a, b, "trim=end_frame=4[p]", "nullsink", count))
        cases.append((a, b, "nullsink", "trim=end_frame=4[p]", count))
with ThreadPoolExecutor(max_workers=12) as pool:
    results = list(pool.map(check, cases))
for good, case, detail in results:
    if not good:
        print(case, detail)
print(sum(g for g, _, _ in results), "of", len(results), "graphs exited with expected counts")
sys.exit(int(not all(g for g, _, _ in results)))
