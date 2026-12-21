# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generate compact public evidence. Refuse incomplete or mixed protocol runs."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median

from bench import BY_ID, HERE, recipes
from media import ensure, sha

LOCK = ("media.py", "bench.py", "score.py", "fields.py", "compare.py", "sources.json")
KEYS = ("eligible", "ceiling", "correct", "accepted", "wrong_time", "one_off",
        "mixed", "mixed_accepted", "foreign", "foreign_accepted", "ambiguous",
        "repeated_on_time", "instants", "instants_found", "no_pairs")
DELTA = ("gained", "lost", "added_other", "removed_other")


def read(folder):
    meta = json.loads((folder/"run.json").read_text())
    files = {k: meta["files"][k] for k in LOCK}
    ensure(files == {k: sha(HERE/k) for k in LOCK}, "Protocol changed")
    meta["files"] = files
    expected = set(meta.pop("expected"))
    ensure({p.stem for p in folder.glob("*.json")} == expected | {"run"}, "Incomplete run")
    for name in sorted(expected):
        r = json.loads((folder/(name+".json")).read_text())
        src = BY_ID[r["source"]]
        ensure(name == r["source"]+"."+r["case"] and r["case"] in recipes(src) and
               all(r[k] == src[k] for k in ("track", "split")), "Unrecognized case")
        for direction in ("forward", "reverse"):
            stats = r["scores"][direction]
            out = dict(track=r["track"], split=r["split"], source=r["source"],
                       recipe=r["case"], direction=direction)
            for profile in ("beta2", "regional"):
                s = stats[profile]
                ensure(s["accepted"] == len(r["maps"][direction][profile]) ==
                       sum(s[k] for k in ("correct", "wrong_time", "ambiguous", "repeated_on_time",
                                          "mixed_accepted", "foreign_accepted")), "Pair accounting")
                ensure(s["correct"] <= s["ceiling"] <= s["eligible"], "Invalid ceiling")
                out.update({profile+"_"+k: s[k] for k in KEYS})
                out[profile+"_relock"] = ("miss" if s.get("relock", "") is None else s.get("relock", ""))
                out[profile+"_order_diff"] = r["scores"]["order_changes"][profile]
            ensure(stats["regional"]["correct"]-stats["beta2"]["correct"] ==
                   stats["delta"]["gained"]-stats["delta"]["lost"], "Mismatched delta")
            out.update({k: stats["delta"][k] for k in DELTA})
            out["identical_endpoints"] = r["identical_endpoints"]
            # No clip, path, fingerprint or raw map is needed in the public ledger.
            yield meta, out


def total(group):
    result = dict(cases=len(group))
    for profile in ("beta2", "regional"):
        data = {}
        for key in KEYS:
            data[key] = sum(r[profile+"_"+key] for r in group)
        relock = [r[profile+"_relock"] for r in group if r[profile+"_relock"] != ""]
        success = [v for v in relock if v != "miss"]
        data.update(relock_trials=len(relock), relock_failures=relock.count("miss"),
                    median_delay_frames=median(success) if success else None,
                    order_changed_cases=sum(r[profile+"_order_diff"] > 0 for r in group))
        for rate, base in (("precision", "accepted"), ("coverage", "eligible")):
            data[rate] = round(data["correct"] / data[base], 7) if data[base] else None
        result[profile] = data
    result["delta"] = {key: sum(r[key] for r in group) for key in DELTA}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows, stamp = [], None
    for folder in args.runs:
        for metadata, row in read(folder):
            if stamp is None:
                stamp = metadata
            ensure(stamp == metadata, "Do not pool runs with different environments")
            rows.append(row)
    ensure(rows and not args.out.exists(), "Choose a new destination and supply complete runs")
    report = {"run": stamp, "groups": {}}
    for track, split, direction in sorted({(r["track"], r["split"], r["direction"]) for r in rows}):
        group = [r for r in rows if (r["track"], r["split"], r["direction"]) == (track, split, direction)]
        expected = {(s["id"], c) for s in BY_ID.values() if s["track"] == track
                    and s["split"] == split for c in recipes(s)}
        ensure(len(group) == len(expected) and {(r["source"], r["recipe"]) for r in group} == expected,
               "Expected each source and recipe exactly once per split")
        report["groups"][".".join([track, split, direction])] = total(group)
    args.out.mkdir()
    with (args.out/"cases.csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: list(r.values())[:5]))
    (args.out/"summary.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    main()
