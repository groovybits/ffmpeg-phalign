#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare the same generated files through three ordinary matching paths."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_bridge import clip, fixtures, video


def run(command, ok=(0,)):
    result = subprocess.run(command, capture_output=True, timeout=90, text=True)
    if result.returncode not in ok:
        raise RuntimeError(result.stderr[-2500:])
    return result


def compare(args, left, right):
    cli = run([args.core, "--phash", "mean64", "--temporal", "--sadd", "--check-mixes",
               "--recover-overlays", left, right], ok=(0, 2))
    report = json.loads(cli.stdout)
    expected = report["pairs"]
    assert report["matched_count"] == len(expected)
    inputs = ["-nostdin", "-hide_banner", "-nostats", "-xerror", "-i", left, "-i", right]
    outputs = ["-map", "[r]", "-map", "[c]", "-f", "null", "-"]
    combined = run([args.combined, *inputs, "-filter_complex",
                    "[0:v][1:v]framealign[r][c]", *outputs])
    summary = re.search(r"framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)",
                        combined.stderr)
    assert summary, "No summary from combined build"
    assert tuple(map(int, summary.groups())) == (report["left_count"], report["right_count"], len(expected))
    legacy = [[int(i), int(j), int(d)] for i, j, d in re.findall(
        r"pair=\d+ reference=(\d+) candidate=(\d+) distance=(\d+)", combined.stderr)]
    prototype = run([args.prototype, "-v", "error", *inputs, "-filter_complex",
                     "[0:v][1:v]framealign[x][c];[x]metadata=print:file=-[r]", *outputs])
    actual = []
    for block in prototype.stdout.split("frame:")[1:]:
        tags = dict(line.split("=", 1) for line in block.splitlines()[1:])
        actual.append([int(tags[f"lavfi.framealign.{name}"])
                       for name in ("reference", "candidate", "distance")])
        assert int(tags["lavfi.framealign.pair"]) == len(actual) - 1
        assert int(tags["lavfi.framealign.pairs"]) == len(expected)
        assert int(tags["lavfi.framealign.reference_count"]) == report["left_count"]
        assert int(tags["lavfi.framealign.candidate_count"]) == report["right_count"]
    if expected != actual or expected != legacy:
        raise AssertionError(f"{left.name} vs {right.name} counts: CLI={len(expected)} "
                             f"combined={len(legacy)} prototype={len(actual)}")
    return actual


def cases():
    yield from fixtures()
    # The ordinary profile skips ambiguous repeated positions. Keep those
    # positions out of the unique-pair denominator when counting omissions.
    ids = list(range(120))
    yield "repeat_23976_29970", ids[:96], [i * 4 // 5 for i in ids], "24000/1001", "30000/1001", False
    yield "repeat_24_25", ids, [i * 24 // 25 for i in range(125)], "24", "25", False
    yield "drop_50_25", ids, ids[::2], "50", "25", False
    yield "start_trim", ids, ids[15:], "25", "25", False
    yield "identity", ids, ids, "25", "25", False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prototype")
    parser.add_argument("combined")
    parser.add_argument("core")
    args = parser.parse_args()
    media = list(clip(120, 1)) + list(clip(1200, 13))
    assert len(set(media)) == len(media)
    runs = 0
    unique = 0
    pairs = 0
    print("case,direction,unique_truth,matched,wrong,ambiguous")
    with tempfile.TemporaryDirectory() as folder:
        for name, a, b, rate_a, rate_b, lossy in cases():
            x, y = Path(folder) / f"{name}-a.mkv", Path(folder) / f"{name}-b.mkv"
            video(x, [media[i] for i in a], rate_a)
            video(y, [media[i] for i in b], rate_b, lossy)
            for direction, left, right, ixs, jxs in [("ab", x, y, a, b), ("ba", y, x, b, a)]:
                rows = compare(args, left, right)
                ca, cb = Counter(ixs), Counter(jxs)
                truth = sum(ca[k] == cb[k] == 1 for k in ca)
                wrong = sum(ixs[i] != jxs[j] for i, j, _ in rows)
                ambiguous = sum(ca[ixs[i]] > 1 or cb[jxs[j]] > 1 for i, j, _ in rows)
                print(f"{name},{direction},{truth},{len(rows)},{wrong},{ambiguous}", flush=True)
                assert not wrong and not ambiguous, (name, direction)
                if name in {"identity", "start_trim"}:
                    assert len(rows) == truth, (name, direction)
                runs += 1
                unique += truth
                pairs += len(rows)
    print(f"{runs} maps agree across CLI, combined and prototype. "
          f"Matched {pairs}/{unique} uniquely corresponding pictures.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    main()
