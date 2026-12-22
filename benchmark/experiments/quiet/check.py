# SPDX-License-Identifier: LGPL-2.1-or-later
"""Test a reciprocal one-frame veto, without adding or retiming any pairs."""
import argparse
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
import compare
import media as m
import score

Y = 256 * 144
TARGET = ("e124e93e0f57cc6477754a4e8e408d3317934f9a3a7dd2472041082b550ffdc2",
          "3d2a73d25cbfa5252366538205aa777461291a13ec9d55870cae5efb1d482400")


def review(raw, stamps, pairs):
    """Compare first differences over seven pictures against both adjacent shifts.

    At either endpoint of an accepted pair hold one deck fixed and move the
    other by one sample. Both tests must prefer the same relative direction.
    The edit map and the absolute difference between the clocks are not inputs.
    """
    @lru_cache(maxsize=96)
    def transition(i, j):
        aa, bb = (np.frombuffer(deck[k+1], np.uint8).astype(np.int32) -
                  np.frombuffer(deck[k], np.uint8) for deck, k in zip(raw, (i, j)))
        return tuple(int(product[sl].sum(dtype=np.int64))
                     for sl in (slice(Y), slice(Y, None))
                     for product in (aa * aa, bb * bb, aa * bb))

    def cosine(i, j):
        sums = [sum(xs) for xs in zip(*(transition(i+d, j+d) for d in range(-3, 3)))]
        return tuple(sums[p+2] / math.sqrt(sums[p]*sums[p+1]) if sums[p]*sums[p+1] else 0.
                     for p in (0, 3))

    def vote(i, j):
        intervals = []
        for pts, k in zip(stamps, (i, j)):
            if k < 4 or k+4 >= len(pts):
                return
            intervals += [pts[t+1]-pts[t] for t in range(k-4, k+4)]
        if min(intervals) <= 0 or max(intervals)-min(intervals) > 1:
            return
        y, c = cosine(i, j)
        options = {d: (cosine(i, j+d), cosine(i-d, j)) for d in (-1, 1)}
        for d, ((y1, c1), (y2, c2)) in options.items():
            # The alternative must beat the current link and opposite shift
            # separately on each deck. Strong opposing colour blocks the veto.
            if (min(y1, y2) >= .50 and y1-max(y, options[-d][0][0]) >= .05
                    and y2-max(y, options[-d][1][0]) >= .05
                    and not (c >= .25 and c-max(c1, c2) >= .05)):
                return d, [round(v, 5) for v in (y, y1, y2, c, c1, c2)]

    votes = {(i,j): vote(i,j) for i,j in pairs}
    flagged = {}
    for (i,j), v in votes.items():
        if not v:
            continue
        triplet = [(i+k, j+k) for k in range(3)]
        if all(votes.get(key) and votes[key][0] == v[0] for key in triplet):
            for key in triplet:
                flagged[key] = votes[key]
    return flagged


def native(ff, paths, stamps):
    cmd = [ff, "-nostdin", "-hide_banner", "-nostats", "-xerror", "-filter_complex_threads", "1"]
    for path in paths:
        cmd.extend(["-protocol_whitelist", "file,pipe", "-threads", "1", "-i", path])
    cmd += ["-filter_complex", "[0:v][1:v]phalign=window=8:distance=10:sadd=1:log=1[a][b]",
            "-map", "[a]", "-map", "[b]", "-f", "null", "-"]
    log = compare._invoke(cmd).stderr.decode()
    rows = re.findall(r"pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) "
                      r"reference_pts=(-?\d+) candidate_pts=(-?\d+)", log)
    m.ensure(len(rows) == log.count("pair="), "Native log changed")
    out = []
    for k, row in enumerate(rows):
        n, i, j, bits, a, b = map(int, row)
        m.ensure(k == n and 0 <= bits <= 64 and [a,b] == [stamps[0][i], stamps[1][j]],
                 "Native clock, index or distance mismatch")
        out.append((i,j))
    return out


def cases():
    seq = list(range(m.N))
    yield "avc", seq
    yield "identity", seq
    yield "heavy", seq
    yield "trim_one", seq[1:]
    yield "delay_one", [None]+seq
    yield "drop_one", seq[:60]+seq[61:]
    yield "repeat_one", seq[:60]+seq[59:]
    yield "repeat_drop", seq[:60]+seq[59:67]+seq[68:]
    yield "drift", seq
    yield "cut_hold", seq[:45]+[44]*5+seq[51:]
    yield "weak_echo", seq


def synthetic(mode):
    test = m.chunks(m.ff("-f", "lavfi", "-i", "testsrc2=size=256x144:rate=30:duration=4",
                         "-threads", "1", "-f", "rawvideo", "pipe:1"), m.N)
    if mode == "moving":
        return test
    if mode == "small":
        # Most of the frame is stationary. Retain a compact moving window.
        out = []
        for f in test:
            dest = bytearray(test[0])
            for start, h, w in ((0,144,256), (Y,72,128), (5*Y//4,72,128)):
                for row in range(h//3, 2*h//3):
                    r = slice(start+row*w+w//4, start+row*w+w//2)
                    dest[r] = f[r]
            out.append(bytes(dest))
        return out
    # Luma stays fixed while both chroma planes change.
    return [test[0][:Y]+f[Y:] for f in test]


def assemble(name, source_name, ref, ids, tmp):
    data = [ref[k] if k is not None else bytes([16])*Y+bytes([128])*(Y//2) for k in ids]
    truth = [[k] if k is not None else [] for k in ids]
    if name == "weak_echo":
        for i in range(10, m.N-1, 4):
            data[i] = m.mix(ref[i], ref[i+1], 12)
            truth[i] = [i,i+1]
    ar, br = ("24", "25") if name == "drift" else (m.CLOCK, m.CLOCK)
    paths = [tmp/"ref.mkv", tmp/"del.mkv"]
    enc = {"identity":"identity", "heavy":"crushed"}.get(name, "avc")
    stamps = [m.encode(ref, ar, paths[0], "identity"), m.encode(data, br, paths[1], enc)]
    raw = [m.decode(p, len(x)) for p,x in zip(paths, (ref,data))]
    m.ensure(raw[0] == ref, "Reference changed")
    if source_name == "container" and name == "avc":
        m.ensure(tuple(hashlib.sha256(b"".join(fs)).hexdigest() for fs in raw) == TARGET,
                 "This build produced different pixels from the locked failure")
    return paths, raw, truth, stamps


def run_case(name, source_name, ref, ids, tools, tmp, traces=None):
    paths, raw, truth, stamps = assemble(name, source_name, ref, ids, tmp)
    row = {}
    for profile, (cli, ff) in tools.items():
        directed = []
        for step in (1, -1):
            pairs = compare.run(cli, ff, profile, paths[::step], raw[::step], tmp)
            flags = review(raw[::step], stamps[::step], pairs)
            directed.append(([p[::step] for p in pairs],
                             {p[::step]: d*step for p,(d,_) in flags.items()}))
            if step == 1:
                evidence = [[*p,d,*v] for p,(d,v) in flags.items()]
        m.ensure(directed[0] == directed[1], "Order-dependent decision")
        pairs, veto = directed[0]
        if traces is not None:
            flags = compare.FLAGS + (["--regional-recovery"] if profile == "regional" else [])
            proc = compare._invoke([cli, *flags, *paths], allowed=(0,2),
                                   env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
            details = json.loads(proc.stdout)
            m.ensure([tuple(p[:2]) for p in details["pairs"]] == pairs, "Changed pair list")
            traces[profile] = dict(pairs=details["pairs"],
                                   initial_withheld=(details.get("regional") or {}).get("initial_withheld", []))
        before, initial = score.score(ref, truth, pairs)
        after, final = score.score(ref, truth, [p for p in pairs if p not in veto])
        if source_name == "container" and name == "avc":
            m.ensure(pairs == [(69,70),(70,71),(71,72)], "Failure map changed")
        row[profile] = dict(before=before, after=after, lost=len(initial-final), votes=evidence)
    for step, label in ((1, "forward"), (-1, "reverse")):
        xy = native(tools["regional"][1], paths[::step], stamps[::step])
        row["phalign_"+label] = score.score(ref, truth, [p[::step] for p in xy])[0]
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("beta2","regional"):
        p.add_argument("--"+key, nargs=2, type=Path, required=True, metavar=("CLI","FFMPEG"))
    p.add_argument("--cache", type=Path)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--trace", action="store_true", help="Inspect the target and weak echo control only")
    a = p.parse_args()
    m.ensure(not a.out.exists(), "Use a new output path")
    m.room(a.out.parent, 16*2**30)
    table = {}
    tools = {"beta2":a.beta2, "regional":a.regional}
    with TemporaryDirectory(dir=a.out.parent) as folder:
        source = m.source(bench.BY_ID["container"], a.cache, Path(folder), a.offline, 16*2**30)
        for kind in ("container", "moving", "small", "chroma"):
            if a.trace and kind not in ("container", "moving"):
                continue
            ref = m.decode(source,m.N,True) if kind=="container" else synthetic(kind)
            for name, ids in cases():
                m.room(a.out.parent, 16*2**30)
                label = kind+"."+name
                if a.trace and label not in ("container.avc", "moving.weak_echo"):
                    continue
                traces = {} if a.trace else None
                with TemporaryDirectory(dir=folder) as tmp:
                    row = run_case(name, kind, ref, ids, tools, Path(tmp), traces)
                table[label] = traces if a.trace else row
                r = row["regional"]
                print(label, r["before"]["correct"], r["before"]["wrong_time"],
                      len(r["votes"]), r["lost"], flush=True)
    with a.out.open("x") as f:
        json.dump(table, f, separators=(",", ":"), sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()
