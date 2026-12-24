# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare two CLI/filter pairs on selected, fixed development cases, offline."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

BETA = Path(__file__).resolve().parents[1] / "beta3"
sys.path.insert(0, str(BETA))
from audit import FIELDS
from replay import batch, bench, ensure, m

GROUPS = ("crushed", "avc", "unrelated", "bff_wrong", "tff_wrong", "native_wrong")
CONTROLS = (
    "akiyo.gap_48", "bus.ad_insert", "mobile.freeze", "portrait-quiet.replay",
    "landscape-active.blackout", "akiyo.bff_bwdif", "mobile.tff_yadif",
    "portrait-quiet.tff_burn", "landscape-active.bff_single", "bus.tff_soft",
)


def frozen_scope():
    path = BETA / "release-scope.json"
    ensure(m.sha(path) == "9e8416512500aeca1afc578e7d40e3f1a84d8ed33d222ad64ec352eeddde6ba0",
           "The frozen comparison list changed")
    return json.loads(path.read_text())


def assignments(rate=False, variable=False):
    scope = {}
    for key, row in frozen_scope().items():
        if row["split"] != "development":
            continue
        recipe = key.split(".")[1]
        if rate or variable:
            if recipe != ("variable_pts" if variable else "30_to_25"):
                continue
        elif recipe not in GROUPS and key not in CONTROLS:
            continue
        scope[key] = row
    ensure(len(scope) == (5 if rate or variable else 36), "Unexpected number of development cases")
    return scope


def fixture(key, spec, result):
    # The fixture digest covers decoded pictures, clocks and the edit list.
    truth = {name: result[name] for name in (*FIELDS, "unique")}
    packed = json.dumps(truth, sort_keys=True, separators=(",", ":")).encode()
    ensure(hashlib.sha256(packed).hexdigest() == spec["sha256"], key + " changed inputs")
    ensure(len(truth["unique"]) == spec["targets"], key + " changed denominator")
    return set(map(tuple, truth["unique"]))


def check(key, spec, result):
    valid = fixture(key, spec, result)
    maps = result["maps"]
    ensure(maps["forward"] == maps["reverse"], key + " pair map changed on reversal")
    pairs = [tuple(p) for p in maps["forward"]["regional"]]
    ensure(all(i < u and j < v for (i, j), (u, v) in zip(pairs, pairs[1:])),
           key + " crossing or repeated pair")
    ensure(set(pairs) <= valid, key + " wrong time or extra pair")
    f, r = (result["audit"][d] for d in ("forward", "reverse"))
    ensure(f["distance"] == r["distance"] and len(pairs) == len(f["distance"])
           and f["pts_us"] == r["pts_us"][::-1]
           and f["output_sha256"] == r["output_sha256"][::-1]
           and [[j, i, n] for i, j, n in f["steps"]] == r["steps"],
           key + " clocks, distances, steps or decoded output differed on reversal")
    return dict(zip(pairs, f["distance"]))


def compare(key, spec, baseline, trial):
    old, new = (check(key, spec, record) for record in (baseline, trial))
    ensure(old.items() <= new.items(), key + " lost a pair or changed its distance")
    return Counter(cases=1, targets=spec["targets"], before=len(old), after=len(new),
                   gained=len(new) - len(old), missed=spec["targets"] - len(new))


def run(args, cases, label):
    paths = [(getattr(args, label) / name).resolve(strict=True) for name in ("framealign", "ffmpeg")]
    stamps = [bench.fingerprint(p) for p in paths]
    folder = args.out / label
    recipes = bench.recipes

    def selected(row):
        return [c for c in recipes(row) if row["id"] + "." + c in cases]

    rows = [row for row in bench.SOURCES if row["split"] == "development" and selected(row)]
    with patch.object(bench, "recipes", selected):
        batch(args, {"regional": paths}, folder, rows, {"matchers": stamps})
    ensure(stamps == [bench.fingerprint(p) for p in paths], "Build changed while running")
    return folder


def main():
    scope = assignments()
    rates = assignments(True)
    variable = assignments(variable=True)
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("cache", "out", "baseline", "trial"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--case", action="append", choices=sorted(scope.keys() | rates.keys() | variable.keys()))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--rate", action="store_true", help="Run the five separate 30 to 25 fps cases")
    group.add_argument("--variable", action="store_true", help="Run the five variable timestamp cases")
    parser.add_argument("--with-crowd", action="store_true",
                        help="Include locally authorized research material")
    parser.add_argument("--floor-gib", type=int, default=16)
    args = parser.parse_args()
    if args.rate:
        scope = rates
    elif args.variable:
        scope = variable
    args.source = None
    ensure(args.floor_gib >= 0, "Invalid storage floor")
    cases = {key: spec for key, spec in scope.items()
             if (not args.case or key in args.case)
             and (args.with_crowd or bench.BY_ID[key.split(".")[0]]["track"] == "core")}
    ensure(cases and set(args.case or []) <= cases.keys(), "Check case name and research permission")
    args.cache = args.cache.resolve(strict=True)
    args.out.mkdir(parents=True, exist_ok=False)
    folders = [run(args, cases, label) for label in ("baseline", "trial")]
    total = Counter()
    for key, spec in cases.items():
        records = [json.loads((p / (key + ".json")).read_text()) for p in folders]
        result = compare(key, spec, *records)
        total.update(result)
        print(f"{key}: {result['before']} -> {result['after']} of {result['targets']}")
    print(json.dumps(dict(total), sort_keys=True))


if __name__ == "__main__":
    main()
