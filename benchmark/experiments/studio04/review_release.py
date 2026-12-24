# SPDX-License-Identifier: LGPL-2.1-or-later
"""Audit two complete release_replay.py directories. Write JSON and exit nonzero on regressions.

Count each comparison once. CPU microseconds include both input orders for each tool.
Recoverable means room in a strictly ordered map, without a claim of visual certainty.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import BETA, check, compare, fixture, frozen_scope
from audit import audit, read
from release_replay import GROUPS, ROOT, bench, cases, ensure, m
from score import ceiling


def manifests(roots, scope):
    files = [ROOT/"sources.json", *ROOT.glob("*.py"), BETA/"replay.py", BETA/"release_replay.py"]
    pins = {f.name: m.sha(f) for f in files}
    builds, folders = {}, {}
    for track, split, folder in GROUPS:
        names = [r["id"] + "." + c for r in bench.SOURCES
                 if (r["track"], r["split"]) == (track, split) for c in cases(r)]
        for label, root in roots.items():
            meta = read(root / folder / "run.json")
            ensure(meta.pop("expected") == names and meta["files"] == pins,
                   f"{label}/{folder} changed scope or replay")
            ensure(builds.setdefault(label, meta) == meta, f"{label} mixed builds")
        folders.update(dict.fromkeys(names, folder))
    ensure(len(folders) == 386 and folders.keys() == scope.keys(), "Incomplete comparison list")
    ensure(builds["baseline"]["encoders"] == builds["trial"]["encoders"], "Encoder drift")
    return folders, {label: meta["matchers"]["regional"] for label, meta in builds.items()}


def room(truth, anchors):
    bounds = [(-1, -1), *anchors, (float("inf"), float("inf"))]
    return sum(ceiling((i, j) for i, j in truth if a < i < x and b < j < y)
               for (a, b), (x, y) in zip(bounds, bounds[1:]))


def measure(key, spec, baseline, trial):
    old = check(key, spec, baseline)
    truth = fixture(key, spec, trial)
    seq = list(map(tuple, trial["maps"]["forward"]["regional"]))
    good = set(seq) & truth
    counts = Counter(cases=1, targets=len(truth), before=len(old), after=len(good),
                     gained=len(good - old.keys()), lost=len(old.keys() - good),
                     wrong=sum(pair not in truth for pair in seq),
                     duplicates=len(seq) - len(set(seq)), missed=len(truth) - len(good),
                     no_target=int(not truth), correct_abstentions=int(not truth and not seq),
                     empty_with_targets=int(bool(truth) and not seq))
    try:
        compare(key, spec, baseline, trial)
        for label, record in (("baseline", baseline), ("trial", trial)):
            trace = audit(record, record["maps"]["forward"]["regional"])
            for cli, ffmpeg in trace["cpu_us"]:
                counts[label + "_cli_cpu_us"] += cli
                counts[label + "_ffmpeg_cpu_us"] += ffmpeg
    except ValueError as exc:
        # Return diagnostics separately. A failed parity check must not inflate totals.
        return counts, str(exc)
    counts["recoverable"] = room(truth, seq)
    counts["order_blocked"] = counts["missed"] - counts["recoverable"]
    return counts, None


def summarize(roots):
    scope = frozen_scope()
    folders, builds = manifests(roots, scope)
    totals = defaultdict(Counter)
    failures = {}
    for key, spec in scope.items():
        paths = [roots[name] / folders[key] / (key + ".json") for name in ("baseline", "trial")]
        row, error = measure(key, spec, *map(read, paths))
        if error:
            failures[key] = dict(error=error, forward=row)
            continue
        split, recipe = spec["split"], key.split(".")[1]
        for label in ("all", split, "condition/" + recipe, split + "/" + recipe):
            totals[label].update(row)
    return dict(ok=not failures, builds=builds, verified=totals, failures=failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "trial"):
        parser.add_argument("--" + name, type=Path, required=True)
    report = summarize(vars(parser.parse_args()))
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
