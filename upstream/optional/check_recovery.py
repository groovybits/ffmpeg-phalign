#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check the separately applied recovery patch using generated fixtures."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from parity import clip, compare, fixtures, run, video
from recovery import CASES, MODES, decode, direct, library, recovery


def check_conflicts(binary):
    for options in ("relock=1:file_recovery=1", "file_recovery=1:relock=1"):
        graph = f"testsrc2=s=128x96:r=1:d=1,split[a][b];[a][b]framealign={options}[x][y]"
        p = subprocess.run([binary, "-nostdin", "-v", "error", "-filter_complex", graph,
                            "-map", "[x]", "-map", "[y]", "-f", "null", "-"],
                           capture_output=True, timeout=10, text=True)
        assert p.returncode and "mutually exclusive" in p.stderr, p.stderr


def prototype(binary, left, right, mode, clocks=None, guard=False):
    options = f"{mode}=1" if mode else "relock=0:file_recovery=0"
    if guard:
        options += ":guard_replays=1"
    graph = (f"[0:v][1:v]framealign={options}[r][c];"
             "[r]metadata=print:file=ref.txt[x];[c]metadata=print:file=cand.txt[y]")
    with tempfile.TemporaryDirectory() as folder:
        command = [str(binary), "-nostdin", "-v", "error", "-xerror", "-i", left, "-i", right,
                   "-filter_complex", graph, "-map", "[x]", "-map", "[y]", "-f", "null", "-"]
        p = subprocess.run(command, capture_output=True, timeout=90, cwd=folder, text=True)
        if p.returncode:
            raise RuntimeError(p.stderr[-2500:])
        ref, cand = [(Path(folder) / f).read_text() for f in ("ref.txt", "cand.txt")]
    assert ref == cand, "Output metadata differ"
    rows = []
    blocks = ref.split("frame:")[1:]
    for index, block in enumerate(blocks):
        fields = dict(line.removeprefix("lavfi.framealign.").split("=", 1)
                      for line in block.splitlines()[1:] if line.startswith("lavfi.framealign."))
        assert fields.get("recovery_mode") == mode
        assert fields.get("guard_replays") == ("1" if guard else None)
        assert int(fields["pair"]) == index and int(fields["pairs"]) == len(blocks)
        row = [int(fields[key]) for key in ("reference", "candidate", "distance")]
        assert not rows or (rows[-1][0] < row[0] and rows[-1][1] < row[1])
        assert 0 <= row[0] < int(fields["reference_count"])
        assert 0 <= row[1] < int(fields["candidate_count"])
        if clocks is not None:
            for pos, side, times in zip(row[:2], ("reference", "candidate"), clocks):
                assert int(fields[side + "_count"]) == len(times)
                assert int(fields[side + "_us"]) == times[pos], (left, right, side, pos)
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("prototype", "combined", "core", "library"):
        parser.add_argument(field)
    args = parser.parse_args()
    args.prototype = Path(args.prototype).resolve(strict=True)
    check_conflicts(args.prototype)
    batch = library(args.library)
    pictures = list(clip(120, 1)) + list(clip(1200, 13))
    assert len(set(pictures)) == len(pictures)
    print("case,direction,mode,truth,correct,missing,wrong")
    with tempfile.TemporaryDirectory() as folder:
        for name, a, b, ar, br, lossy in fixtures():
            if name not in CASES | {"repeat_24_30", "drop_60_30"}:
                continue
            x, y = Path(folder) / f"{name}-a.mkv", Path(folder) / f"{name}-b.mkv"
            video(x, [pictures[i] for i in a], ar)
            video(y, [pictures[i] for i in b], br, lossy)
            data = {x: decode(x), y: decode(y)}
            for direction, left, right, ids, other in (("ab", x, y, a, b), ("ba", y, x, b, a)):
                ca, cb = Counter(ids), Counter(other)
                target = {(i, other.index(v)) for i, v in enumerate(ids) if ca[v] == cb[v] == 1}
                for mode, flags in ((None, 0), *MODES.items()):
                    # compare() invokes the prototype with options omitted. Repeat with both
                    # explicitly off, then test each recovery mode in isolation.
                    expected = (recovery(args, left, right, mode) if mode else
                                compare(args, left, right))
                    rows = prototype(args.prototype, left, right, mode)
                    assert rows == expected == direct(batch, data[left], data[right], flags), (
                        name, direction, mode)
                    actual = {(i, j) for i, j, _ in rows}
                    hit, missed, wrong = len(actual & target), len(target - actual), len(actual - target)
                    print(f"{name},{direction},{mode or 'ordinary'},{len(target)},{hit},{missed},{wrong}",
                          flush=True)
                    assert not wrong
                    if mode and name in CASES:
                        assert not missed


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    main()
