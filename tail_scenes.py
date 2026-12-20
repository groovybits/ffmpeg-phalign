"""Two 80-frame procedural scenes with continuous or reversed motion after frame 68."""
import numpy as np

from sequence_scenes import _pack, COUNT, W, H


def scene(name, turn):
    y, x = np.indices((H, W), dtype=float)
    frames = []
    for t in range(COUNT):
        # Mirror time around a non-integral point so reversal creates no exact copy.
        f = 136.625 - t if turn and t >= 69 else t
        if name == 'dials':
            # Offset wheels with engraved scales turning at different speeds.
            a = np.where(x < 128, x - 64, x - 192)
            b = y - 72
            r = np.hypot(a, b)
            angle = np.arctan2(b, a) + f*np.where(x < 128, .057, -.089)
            ring = (r > 15) & (r < 61)
            ink = np.maximum(np.cos(angle*37), 0)**4
            face = 158 - 94*ink*(r > 40) + 26*np.sin(3*angle + .25*r)
            face -= 70*(np.cos(angle) > .988)
            luma = np.where(ring, face, 61 + 6*np.sin(.62*y + .15*x))
            cb = np.where(ring, 125 + 24*np.cos(angle), 109)
            cr = np.where(ring, 122 + 33*np.sin(angle*2), 139)
        elif name == 'slats':
            # Narrow overlapping vertical slats travel past a patterned wall.
            u = x - 2.68*f + 4*np.sin(.07*y + .03*f)
            v = y + .68*f
            mask = (u % 17 < 8) & (y > 19) & (y < 119)
            luma = np.where(mask, 165 + 30*np.cos(.5*v + u*.27),
                            83 + 27*np.sin(x*.16)*np.cos(y*.08))
            luma += 23*np.cos(.063*u)*mask
            cb = np.where(mask, 90 + .22*y, 134 + 16*np.sin(x*.09))
            cr = np.where(mask, 160 + 22*np.cos(u*.102), 126 + .07*y)
        else:
            raise ValueError(name)
        frames.append(_pack(luma, cb, cr))
    return np.stack(frames)
