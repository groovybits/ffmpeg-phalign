#!/usr/bin/env python3
"""Check the FFmpeg output plan against both sinks on POSIX, including SIGINT."""
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from verify_pair_output import generate


def collect(args, phase):
    frames, log = bytearray(), bytearray()
    sent = False
    deadline = time.monotonic() + 15
    with selectors.DefaultSelector() as events, subprocess.Popen(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            events.register(proc.stdout, selectors.EVENT_READ, frames)
            events.register(proc.stderr, selectors.EVENT_READ, log)
            while events.get_map():
                if time.monotonic() > deadline:
                    raise TimeoutError("FFmpeg did not finish")
                for key, _ in events.select(.2):
                    chunk = os.read(key.fd, 32768)
                    if not chunk:
                        events.unregister(key.fileobj)
                        continue
                    key.data.extend(chunk)
                    if sent or phase == "clean":
                        continue
                    if phase == "capture":
                        if not all(re.search(rb"Parsed_showinfo_%d [^\n]* n:\s*8 " % k, log)
                                   for k in (0, 1)):
                            continue
                        assert not frames
                    elif not re.search(rb"(?m)^1,\s+4,\s+4,.*\n", frames):
                        continue
                    proc.send_signal(signal.SIGINT)
                    sent = True
            code = proc.wait(timeout=3)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)
    assert sent == (phase != "clean")
    assert (code != 0) == sent, (code, log[-600:])
    return code, log.decode(errors="replace"), frames.decode()


def check(ff, names, phase, expected=None):
    args = [ff, "-hide_banner", "-nostdin", "-nostats", "-filter_complex_threads", "1"]
    for name in names:
        if phase == "capture":
            args += ["-re"]
        args += ["-i", name]
    graph = "[0:v]showinfo[l];[1:v]showinfo[r];[l][r]framealign=relock=1:max_pairs=61[a][b]"
    code, log, data = collect(args + ["-filter_complex", graph, "-map", "[a]", "-map", "[b]",
                                     "-threads", "1", "-flush_packets", "1", "-f", "framehash", "-"], phase)
    # Labels identify decisions at the filter. Count deliveries independently at each sink.
    plans = re.findall(r"pair_output limit=61 available=(\d+) planned=(\d+) omitted=0", log)
    assert len(plans) == 1 and "emitted=" not in log, log[-600:]
    available, planned = map(int, plans[0])
    assert available == planned and f"matched={planned} scope=plan" in log
    dispatch = re.findall(r"\bpair=\d+ .*", log)
    assert all(" stage=dispatch" in row for row in dispatch)
    pads = [[], []]
    for row in data.splitlines():
        if row and not row.startswith("#"):
            stream, *fields = map(str.strip, row.split(","))
            pads[int(stream)].append(fields)
    assert pads[0] == pads[1] and len(pads[0]) <= len(dispatch) <= planned
    if phase == "clean":
        assert planned == len(pads[0]) == 60
        assert [int(row[1]) for row in pads[0]] == list(range(60))
    else:
        assert "received signal 2" in log
        assert pads[0] == expected[:len(pads[0])] and len(pads[0]) < len(expected)
        if phase == "drain":
            assert planned == len(expected) and len(pads[0]) >= 5
    print(json.dumps(dict(first=names[0], phase=phase, status=code, planned=planned,
                          dispatched=len(dispatch), delivered=list(map(len, pads)))))
    return pads[0]


if __name__ == "__main__":
    if not __debug__ or os.name != "posix" or len(sys.argv) != 2:
        raise SystemExit("Run python3 verify_cancel.py PAIR_DIRECTORY on POSIX")
    binary = (Path(sys.argv[1]) / "ffmpeg").resolve(strict=True)
    before = Path.cwd()
    with TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            generate()
            for inputs in [("master.y4m", "lead.y4m"), ("lead.y4m", "master.y4m")]:
                baseline = check(binary, inputs, "clean")
                for mode in ("capture", "drain"):
                    check(binary, inputs, mode, baseline)
        finally:
            os.chdir(before)
