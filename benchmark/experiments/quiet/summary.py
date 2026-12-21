# SPDX-License-Identifier: LGPL-2.1-or-later
"""Summarize a complete result and fail on a lost unique link or changed target."""
from collections import Counter
import json
from pathlib import Path
import sys

from check import cases, m

results = json.loads(Path(sys.argv[1]).read_text())
sources = ("container", "moving", "small", "chroma")
m.ensure(set(results) == {s+"."+k for s in sources for k, _ in cases()}, "Incomplete cases")
for profile in ("beta2", "regional", "phalign_forward", "phalign_reverse"):
    print(profile)
    for src in (*sources, "all"):
        totals = Counter()
        for name, record in results.items():
            if src != "all" and not name.startswith(src+"."):
                continue
            row = record[profile]
            before, after = row.get("before", row), row.get("after", row)
            if "votes" in row:
                m.ensure(row["lost"] == 0 and before["correct"] == after["correct"],
                         "Lost a correct link: "+name)
                m.ensure(before["accepted"]-len(row["votes"]) == after["accepted"],
                         "Pair accounting changed")
                if name == "container.avc":
                    m.ensure([v[:3] for v in row["votes"]] == [[i,i+1,-1] for i in (69,70,71)],
                             "Target veto changed")
            totals.update(eligible=before["eligible"], correct=before["correct"],
                          missed=before["eligible"]-before["correct"], accepted=before["accepted"],
                          wrong_time=before["wrong_time"], kept=after["accepted"],
                          wrong_left=after["wrong_time"], repeated=after["repeated_on_time"],
                          mixed=after["mixed_accepted"], ambiguous=after["ambiguous"],
                          foreign=after["foreign_accepted"], lost=row.get("lost",0))
        print(src, dict(totals))
