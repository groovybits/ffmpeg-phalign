# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify the same generated edit on the released CLI and both FFmpeg output pads."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cadence-repeat'))
from run import run  # noqa: E402

build, a, b = [Path(s).resolve() for s in sys.argv[1:]]
truth = [(i + int(i >= 15), i) for i in range(47)]
data = {}
for name, x, y in [('forward', a, b), ('reverse', b, a)]:
    rows = run(build, x, y, True, 'regional')['pairs']
    normal = [(i, j, d) if name == 'forward' else (j, i, d) for i, j, d in rows]
    if [(i, j) for i, j, d in normal] != truth:
        raise ValueError('Incorrect edit map ' + name)
    if name == 'forward':
        previous = normal
    elif normal != previous:
        raise ValueError('Reversed distance changed')
    data[name] = dict(pairs=len(rows), wrong=0, missing=0,
                      output_pictures=2*len(rows), max_distance=max(d for i, j, d in rows))
print(json.dumps(data))
