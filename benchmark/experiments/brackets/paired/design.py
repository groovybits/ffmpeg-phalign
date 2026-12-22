# SPDX-License-Identifier: LGPL-2.1-or-later
"""Freeze clips, edit directions and controls before running the paired diagnostic."""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
GOLD = [(i, j) for j, i in enumerate([*range(21), *range(26, 48)])]
# Only score centers with two contiguous neighbors and no deletion between them.
CENTERS = [i for i, j in GOLD if i not in (0, 20, 26, 47)]
TARGETS = {('crew', 192): (-1, 10), ('crew', 48): (1, 33)}
SHIFT = (6, 10, 14, 29, 33, 38)
WINDOWS = {('crew', 192): (6, 10, 18, 29, 39), ('crew', 48): (11, 13, 15, 33, 45),
           ('crew', 103): SHIFT, ('bus', 102): SHIFT, ('mobile', 151): SHIFT}


def plan():
    for key, ids in WINDOWS.items():
        avc = [10, 20] if key in (('crew', 103), ('bus', 102)) else [15]
        for codec, length in [('h264', n) for n in avc] + [('mpeg2video', 15)]:
            cases = [(0, ()), (-1, ids), (1, ids)]
            if key in TARGETS:
                sign, source = TARGETS[key]
                cases.append((sign, (source,)))
            yield key, codec, length, cases


def frozen():
    result = {}
    for group in ('fresh', 'profiles'):
        file = HERE.parent / 'tracking' / (group+'.jsonl')
        for line in file.read_text().splitlines():
            row = json.loads(line)
            title = row.get('title')
            if group == 'profiles':
                if row['profile'] != 'g15' or row['name'] != 'crop.crew.crew.different':
                    continue
                title = 'crew'
            key = (title, row['start'], int(row['profile'][1:]), row['dose'])
            result[key] = (row['streams'], row['pairs'])
    if len(result) != 18:
        raise ValueError('Changed v41 baseline')
    return result
