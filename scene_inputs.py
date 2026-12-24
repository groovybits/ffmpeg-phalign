# Copyright (c) 2026 Christi Kennedy
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Deterministic, generated YUV420p pairs. Ground truth comes from the edit list."""

import numpy as np

W, H = 256, 144

# Frames, texture seed, camera step (x, y), base chroma (U, V).
_SHOTS = {
    "A":     (36, 1,  1,  0,  90, 158),
    "B":     (30, 2, -2,  1, 170, 101),
    "C":     (38, 3,  0, -1, 107,  85),
    "X":     (18, 4,  3,  0, 140, 184),
    "Y":     (22, 5, -1, -2,  79, 132),
    "Lead": (120, 6,  1,  1, 184, 140),
    "A2":    (28, 1,  1,  0,  94, 151),
    "Brief": ( 3, 7, -2, -1, 158,  78),
    "Flash": (72, 8,  0,  1, 116, 156),
    "Pan":   (72, 9, 17,  3, 159, 114),
}

_EDITS = (
    ("insertion",      "A B C",         "A X B C"),
    ("repeated_break", "A X Y B X Y C", "A X Y B C"),
    ("long_lead",      "A B C",         "Lead A B C"),
    ("similar_shots",  "A A2 B C",      "A B C"),
    ("short_cut",      "A B C",         "A Brief B C"),
    ("flash",          "Flash",         "Flash"),
    ("fast_pan",       "Pan",           "Pan"),
)


def _render(label):
    count, seed, dx, dy, u, v = _SHOTS[label]
    rng = np.random.default_rng(seed)
    y, x = np.ogrid[:H, :W]
    # Translate a textured mosaic behind a separately moving striped disc.
    tiles = rng.integers(45, 195, (H // 16, W // 16), dtype=np.int16)
    pattern = tiles[y // 16, x // 16] + ((x * seed + 3 * y) % 25 - 12)
    pattern += rng.integers(-8, 9, (H, W), dtype=np.int16)
    frames = np.empty((count, W * H * 3 // 2), dtype=np.uint8)
    radius = 17 + seed % 5
    for t, frame in enumerate(frames):
        # A2 shares the set and camera motion of A, with different action.
        offset = 9 if label == "A2" else 0
        luma = np.roll(pattern, (dy * t, dx * t + offset), axis=(0, 1))
        cx = 24 + abs((t * (3 + seed % 4) + seed * 39) % 416 - 208)
        cy = 24 + abs((t * (1 + seed % 3) + seed * 21) % 192 - 96)
        if label == "A2":
            cx = W - cx
        disc = (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2
        luma[disc] = np.where(((x - cx + y - cy)[disc] // 5) % 2, 232, 24)
        cells = disc[::2, ::2]
        frame[:W * H] = luma.ravel()
        frame[W * H:W * H * 5 // 4] = np.where(cells, 256 - u, u).ravel()
        frame[W * H * 5 // 4:] = np.where(cells, 256 - v, v).ravel()
        if label == "Flash" and t == 31:
            frame[:W * H] = 235
            frame[W * H:] = 128
    return frames


def cases():
    """Yield pairs with zero-based cut indices and stable per-source frame IDs."""
    starts = {}
    next_id = 0
    for label, (count, *_) in _SHOTS.items():
        starts[label] = next_id
        next_id += count

    for name, left, right in _EDITS:
        result = {"name": name}
        shots = {}
        for side, edit in (("left", left), ("right", right)):
            labels = edit.split()
            ids, cuts = [], []
            for label in labels:
                if label not in shots:
                    shots[label] = _render(label)
                if ids:
                    cuts.append(len(ids))
                first = starts[label]
                ids.extend(range(first, first + len(shots[label])))
            result[side] = np.concatenate([shots[label] for label in labels])
            result[side + "_cuts"] = cuts
            result[side + "_ids"] = ids
            result[side + "_labels"] = labels
        yield result

    # Same visual shot, no shared source positions. A shot-level match must
    # never be interpreted as permission to pair the pictures in order.
    frames = _render("A")
    ids = list(range(starts["A"], starts["A"] + len(frames)))
    yield dict(name="alternating", left=frames[::2], right=frames[1::2],
               left_cuts=[], right_cuts=[], left_ids=ids[::2], right_ids=ids[1::2],
               left_labels=["A"], right_labels=["A"])
