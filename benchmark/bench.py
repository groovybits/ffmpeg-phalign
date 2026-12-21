# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ensomnia Labs alignment benchmark v1. One source group and one case in scratch."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import compare
import fields
import media as m
import score

HERE = Path(__file__).resolve().parent
SOURCES = json.loads((HERE / "sources.json").read_text())
BY_ID = {r["id"]: r for r in SOURCES}


def recipes(row):
    return (list(m.CASES) if row["kind"] == "progressive" else []) + fields.cases(row["kind"])


def fingerprint(path):
    return {"version": subprocess.check_output([path, "-version" if "ffmpeg" in path.name
                                               or "ffprobe" in path.name else "--version"],
                                              timeout=20).decode().splitlines()[0],
            "sha256": m.sha(path)}


def put(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, separators=(",", ":"), sort_keys=True)
        stream.write("\n")


def run_case(row, case, ref, other, path, tmp, tools, export):
    kind = row["kind"]
    diag = {}
    if case in m.CASES:
        raw, truth, ar, br, pts, boundary = m.progressive(ref, case, other)
    else:
        raw, truth, br, diag = fields.render(ref, path, kind, tmp, case)
        ar = fields.ref_rate(kind, case)
        pts = boundary = None
    m.ensure(len(truth) == len(raw) and all(0 <= i < len(ref) for g in truth for i in g),
             "Broken edit list")
    a, b = tmp/"a.mkv", tmp/"b.mkv"
    a_pts = m.encode(ref, ar, a, "identity")
    b_pts = m.encode(raw, br, b, case, pts)
    delivered = m.decode(b, len(raw))
    m.ensure(m.decode(a, len(ref)) == ref, "Reference changed")
    if case == "identity":
        m.ensure(delivered == ref, "Identity changed")
    if case == "hevc10":
        # Native input compatibility is audited separately. Do not conflate
        # the CLI's native conversion with graph format negotiation.
        native = tmp/"native10.mkv"
        b.rename(native)
        m.encode(delivered, br, b, "identity", b_pts)
        m.ensure(m.decode(b, len(raw)) == delivered, "10-to-8 staging changed pixels")
    details = dict(source=row["id"], track=row["track"], split=row["split"], case=case,
                   lineage=truth, boundary=boundary, rate=[ar, br], pts_ms=[a_pts, b_pts],
                   decoded_sha256=[sha256(b"".join(x)).hexdigest() for x in (ref, delivered)],
                   flags=diag, identical_endpoints=sum(len(g)>1 and f in (ref[g[0]],ref[g[1]])
                                                      for f, g in zip(raw, truth)))
    if export:
        export.mkdir()
        for f in tmp.glob("*.mkv"):
            shutil.copyfile(f, export / f.name)
        put(export/"truth.json", details)
        return
    maps = {"forward": {}, "reverse": {}}
    for profile, (cli, ff) in tools.items():
        for label, step in (("forward", 1), ("reverse", -1)):
            pairs = compare.run(cli, ff, profile, [a, b][::step], [ref, delivered][::step], tmp)
            maps[label][profile] = [p[::step] for p in pairs]
    scores = {d: score.paired(ref, truth, mm, boundary) for d, mm in maps.items()}
    scores["order_changes"] = {p: len(set(maps["forward"][p]) ^ set(maps["reverse"][p]))
                               for p in tools}
    return dict(**details, maps=maps, scores=scores)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--track", choices=["core", "crowd"], default="core")
    p.add_argument("--split", choices=["development", "evaluation"], default="development")
    p.add_argument("--source", help="one source ID from sources.json in the selected track and split")
    p.add_argument("--case", help="one applicable recipe name")
    p.add_argument("--cache", type=Path, help="read-only input directory")
    p.add_argument("--offline", action="store_true", help="fail if any required source is absent")
    p.add_argument("--floor-gib", type=int, default=16)
    p.add_argument("--beta2", type=Path, nargs=2, metavar=("CLI", "FFMPEG"))
    p.add_argument("--regional", type=Path, nargs=2, metavar=("CLI", "FFMPEG"))
    out = p.add_mutually_exclusive_group(required=True)
    out.add_argument("--list", action="store_true", help="print planned cases without downloading")
    out.add_argument("--export", type=Path, help="assemble one pair and truth in a new directory")
    out.add_argument("--out", type=Path, help="write evidence to a new directory")
    args = p.parse_args()
    if args.floor_gib < 0:
        p.error("choose a nonnegative floor")
    if args.export and not (args.case and args.source):
        p.error("--export requires --case and --source")
    if args.out and not (args.beta2 or args.regional):
        p.error("provide --beta2 and/or --regional with --out")
    if args.track == "crowd" and not args.list and (not args.cache or args.export):
        p.error("research track requires a local cache and allows scoring only")
    return args


def main():
    args = arguments()
    plan = [(r, [c for c in recipes(r) if not args.case or c == args.case]) for r in SOURCES
            if r["split"] == args.split and r["track"] == args.track
            and (not args.source or args.source == r["id"])]
    plan = [(r, cases) for r, cases in plan if cases]
    m.ensure(plan, "No applicable cases in this split and track")
    if args.list:
        for row, cases in plan:
            print(row["id"], *cases)
        return
    tools = {p: getattr(args, p) for p in ("beta2", "regional") if getattr(args, p)}
    output = args.out or args.export
    root = output.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(root, floor)
    m.ensure(not output.exists(), "Choose a new output folder")
    if args.out:
        output.mkdir()
        put(output/"run.json", dict(version=1, python=platform.python_version(), numpy=np.__version__,
            files={p.name: m.sha(p) for p in [HERE/"sources.json", *HERE.glob("*.py")]},
            encoders=[fingerprint(Path(shutil.which(x))) for x in ("ffmpeg", "ffprobe")],
            matchers={k: [fingerprint(v) for v in pair] for k, pair in tools.items()},
            expected=[r["id"]+"."+case for r, cases in plan for case in cases]))
    completed = 0
    for row, cases in plan:
        with TemporaryDirectory(dir=root) as folder:
            tmp = Path(folder)
            m.room(root, floor)
            path = m.source(row, args.cache, tmp, args.offline, floor)
            ref = (m.decode(path, m.N, True) if row["kind"] == "progressive" else
                   fields.native(path, row["kind"], tmp))
            other = None
            if set(cases) & {"unrelated", "ad_insert"}:
                alt = BY_ID[row["other"]]
                m.ensure(alt != row and (alt["split"], alt["track"]) == (args.split, args.track),
                         "Comparison crosses source groups")
                other = m.decode(m.source(alt, args.cache, tmp, args.offline, floor), m.N, True)
            for case in cases:
                name = row["id"]+"."+case
                print(name, flush=True)
                m.room(root, floor)
                with TemporaryDirectory(dir=tmp) as scratch:
                    result = run_case(row, case, ref, other, path, Path(scratch), tools, args.export)
                    if args.out:
                        put(output/(name+".json"), result)
                completed += 1
    print(f"Completed {completed} cases")


if __name__ == "__main__":
    main()
