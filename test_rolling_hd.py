"""Check both drop directions against generated input indices and raw sample equality."""
from concurrent.futures import ThreadPoolExecutor
import itertools
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

binary = str(Path(sys.argv[1]).resolve())
cases = list(itertools.product(("640x360", "1280x720", "1920x1080"),
                               ("yuv420p", "yuv422p10le"), (False, True)))
workers = min(len(cases), max(1, int(os.environ.get("JOBS", "2"))))
lock = threading.Lock()
active = peak = 0


def check(case):
    global active, peak
    size, fmt, reverse = case
    inputs = "[b][a]" if reverse else "[a][b]"
    graph = (f"testsrc2=s={size}:r=30:d=10,format={fmt},split[a][x];"
             "[x]select='not(eq(n,100))',setpts=N[b];"
             f"{inputs}phalign[r][c];[c][r]psnr=stats_file=stats.txt[p]")
    expected = [(i, i, i+(i>=100)) if reverse else (i, i+(i>=100), i)
                for i in range(299)]
    with tempfile.TemporaryDirectory() as tmp:
        process = subprocess.Popen([binary, "-v", "info", "-nostdin", "-nostats",
                                    "-filter_complex_threads", "1", "-filter_complex",
                                    graph, "-map", "[p]", "-threads", "1", "-f", "null", "-"],
                                   cwd=tmp, stderr=subprocess.PIPE, text=True)
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            _, log = process.communicate(timeout=120)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        finally:
            with lock:
                active -= 1
        if process.returncode:
            raise RuntimeError(log[-500:])
        actual = [tuple(map(int, m)) for m in re.findall(
            r"pair=(\d+) reference=(\d+) candidate=(\d+) ", log)]
        stats = Path(tmp, "stats.txt").read_text().splitlines()
        good = actual == expected and len(stats) == 299 and all(
            "psnr_avg:inf" in line for line in stats)
        return (size, fmt, "drop-A" if reverse else "drop-B",
                len(actual),
                len({p[1:] for p in actual} - {p[1:] for p in expected}),
                sorted({p[1:] for p in expected} - {p[1:] for p in actual})[:6],
                sum("psnr_avg:inf" not in line for line in stats), good)


begin = time.monotonic()
with ThreadPoolExecutor(max_workers=workers) as executor:
    results = list(executor.map(check, cases))
for row in results:
    print(*row)
print("passed", sum(row[-1] for row in results), "peak", peak,
      "seconds", round(time.monotonic()-begin, 2))
sys.exit(int(not all(row[-1] for row in results)))
