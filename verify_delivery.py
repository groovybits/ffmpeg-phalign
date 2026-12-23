#!/usr/bin/env python3
"""Regression checks for compare.py's final map after partial FFmpeg delivery."""
# SPDX-License-Identifier: LGPL-2.1-or-later

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Timer
from unittest.mock import patch

import compare
from verify_pair_output import generate


def check(build, inputs, rust, fault):
    """Use real commands, then inject a controlled fault at the consumer boundary."""
    ffmpeg = build / "ffmpeg"
    dest = Path(f'{inputs[0]}-{int(rust)}-{fault}')
    argv = ["compare.py", ffmpeg, *inputs, dest]
    if rust:
        argv += ["--framealign", build / "framealign"]
    receipts = []

    class Producer(subprocess.Popen):
        # Leave CLI subprocesses alone. Only the metric pass is under test.
        timer = None
        measured = False

        def __init__(self, args, *rest, **kwargs):
            self.metric = Path(args[0]) == ffmpeg
            if self.metric and fault == "interrupt":
                args = [args[0], "-re", *args[1:]]
            super().__init__(args, *rest, **kwargs)
            if self.metric and fault == "interrupt":
                # This process owns its own inputs. Never signal a process
                # group or a PID discovered on the host.
                self.timer = Timer(.35, self.send_signal, args=(signal.SIGINT,))
                self.timer.start()

        def wait(self, *args, **kwargs):
            code = super().wait(*args, **kwargs)
            if self.timer:
                self.timer.cancel()
                self.timer.join()
                self.timer = None
            if not self.metric or self.measured:
                return code
            self.measured = True
            if fault == "interrupt":
                assert code != 0
            else:
                assert code == 0
                for name in ("psnr", "ssim"):
                    path = dest / (name + ".txt")
                    lines = path.read_text().splitlines(keepends=True)
                    assert len(lines) == 60
                    if fault == "truncate-" + name:
                        path.write_text("".join(lines[:-1]))
                    elif fault == "duplicate-" + name:
                        path.write_text("".join(lines[:-1] + [lines[-2]]))
                # Even complete metrics cannot overrule a failed process.
                if fault == "late-error":
                    code = 255
            receipts.append(code)
            return code

    with patch.object(subprocess, "Popen", Producer), patch.object(sys, "argv", list(map(str, argv))), redirect_stdout(StringIO()):
        try:
            status = compare.main()
        except SystemExit as exc:
            assert fault in ("interrupt", "late-error") and "FFmpeg failed" in str(exc)
        except ValueError as exc:
            expected = {"truncate": "Metric count mismatch", "duplicate": "Metric index mismatch"}
            assert str(exc) == expected[fault.split("-")[0]]
        else:
            assert fault == "clean" and status == 0

    assert len(receipts) == 1
    # Raw observations and first-pass JSON are diagnostic material. Only
    # a successful second pass can expose the combined report as map.json.
    report = dest / "map.json"
    assert report.exists() == (fault == "clean"), (fault, receipts)
    if report.exists():
        data = json.loads(report.read_bytes())
        assert data["matched"] == len(data["pairs"]) == 60
        assert all(row["pair"] == n and "psnr" in row and "ssim" in row
                   for n, row in enumerate(data["pairs"]))


def check_publication():
    with TemporaryDirectory() as name:
        dest = Path(name)
        original = {"matched": 0, "pairs": []}
        for point in ("fsync", "link"):
            with patch.object(compare.os, point, side_effect=OSError("simulated output failure")):
                try:
                    compare.publish_map(dest, original)
                except OSError as exc:
                    assert str(exc) == "simulated output failure"
                else:
                    raise AssertionError(point)
            assert not list(dest.iterdir())
        compare.publish_map(dest, original)
        try:
            compare.publish_map(dest, {"matched": 1})
        except FileExistsError:
            pass
        else:
            raise AssertionError("Overwrote an existing map")
        final = dest / "map.json"
        assert list(dest.iterdir()) == [final]
        assert json.loads(final.read_bytes()) == original


def main():
    if not __debug__ or os.name != "posix" or len(sys.argv) != 2:
        raise SystemExit("Run python3 -B verify_delivery.py PAIR_DIRECTORY on POSIX")
    build = Path(sys.argv[1]).resolve(strict=True)
    faults = ("clean", "interrupt", "late-error", "truncate-psnr", "truncate-ssim",
              "duplicate-psnr", "duplicate-ssim")
    check_publication()
    before = Path.cwd()
    with TemporaryDirectory() as tmp, patch.dict(os.environ, FRAMEALIGN_FFMPEG=str(build / "ffmpeg")):
        try:
            os.chdir(tmp)
            generate()
            for inputs in (("master.y4m", "lead.y4m"), ("lead.y4m", "master.y4m")):
                for rust in (False, True):
                    for fault in faults:
                        check(build, inputs, rust, fault)
        finally:
            os.chdir(before)
    print(json.dumps({"publication_controls": 4, "clean_maps": 4, "cancelled_without_map": 4,
                      "late_failure_without_map": 4, "invalid_metrics_without_map": 16}))


if __name__ == "__main__":
    main()
