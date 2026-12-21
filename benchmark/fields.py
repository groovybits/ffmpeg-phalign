"""Field-rate references and controlled interlace conversions for the benchmark.

A reference ID denotes one field instant. Native references reconstruct that
instant with bwdif. Synthetic inputs weave two successive reference pictures
into one MPEG-2 picture. No frame matching is used to generate labels.
"""

import json
import subprocess
from pathlib import Path

import numpy as np


_W, _H = 256, 144
_Y = _W * _H
_SIZE = _Y * 3 // 2
_COUNT = 60  # complete interlaced pictures, each holding two field instants
_RATES = {
    "tff": ("60000/1001", "30000/1001"),
    "bff": ("50/1", "25/1"),
    "pal": ("50/1", "25/1"),
    "ntsc": ("60/1", "30/1"),  # this particular Xiph file declares 30/1
}
_MODES = ("bwdif", "yadif", "single", "wrong", "burn", "soft")


def cases(kind: str) -> list[str]:
    if kind not in ("progressive", "pal", "ntsc"):
        raise ValueError(f"Unknown source kind {kind!r}")
    prefixes = ("tff", "bff") if kind == "progressive" else ("native",)
    return [f"{prefix}_{mode}" for prefix in prefixes for mode in _MODES]


def _rates(kind: str, recipe: str) -> tuple[str, str]:
    if recipe not in cases(kind):
        raise ValueError(f"Unknown {kind} field recipe {recipe!r}")
    return _RATES[recipe.split("_")[0] if kind == "progressive" else kind]


def ref_rate(kind: str, recipe: str) -> str:
    """Return the A deck's field-rate clock for this test."""
    return _rates(kind, recipe)[0]


def _run(command: list[str], data: bytes | None = None) -> bytes:
    result = subprocess.run(command, input=data, capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed: {result.stderr[-1200:].decode(errors='replace')}")
    return result.stdout


def _ffmpeg(source: list[str], output: list[str], data: bytes | None = None) -> bytes:
    return _run([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-filter_threads", "1",
        "-threads", "1", *source, "-map", "0:v:0", "-an", "-sn", "-dn",
        "-threads", "1", *output, "pipe:1",
    ], data)


def _raw(source: list[str], filters: str, count: int, data: bytes | None) -> bytes:
    raw = _ffmpeg(source, [
        "-vf", f"trim=end_frame={_COUNT},{filters},format=yuv420p",
        "-fps_mode", "passthrough", "-frames:v", str(count),
        "-c:v", "rawvideo", "-f", "rawvideo",
    ], data)
    if len(raw) != count * _SIZE:
        raise ValueError(f"Expected {count} complete {_W}x{_H} frames, got {len(raw)} bytes")
    return raw


def _inspect(source: list[str], data: bytes | None, kind: str, order: str, rate: str) -> dict:
    # Limit DV to complete pictures. The sample ends partway through picture 72.
    limit = [] if data is not None else ["-read_intervals", f"%+#{_COUNT}"]
    probe = json.loads(_run([
        "ffprobe", "-v", "error", "-threads", "1", "-select_streams", "v:0",
        *limit, "-show_entries", "stream=width,height,codec_name,r_frame_rate,field_order"
        ":frame=interlaced_frame,top_field_first", "-of", "json", *source,
    ], data))
    stream = probe["streams"][0]
    frames = probe["frames"]
    fmt = {
        "progressive": ("mpeg2video", _W, _H),
        "pal": ("dvvideo", 720, 576),
        "ntsc": ("rawvideo", 720, 486),
    }[kind]
    if (stream["codec_name"], stream["width"], stream["height"]) != fmt or (
        stream["r_frame_rate"] != rate or len(frames) != _COUNT
    ):
        raise ValueError(f"Unexpected {kind} source format, clock or picture count")
    if data is not None and stream["field_order"] != order[0] * 2:
        raise ValueError("MPEG-2 sequence field order changed")
    # football_422_ntsc.y4m has a progressive header despite BFF scanlines.
    interlaced = sum(frame["interlaced_frame"] for frame in frames)
    top = sum(frame["top_field_first"] for frame in frames)
    if interlaced != (_COUNT if kind != "ntsc" else 0) or top != (_COUNT if order == "tff" else 0):
        raise ValueError(f"Unexpected {kind} picture flags for {order}")
    return {"field_pictures": len(frames), "flagged_interlaced": interlaced,
            "flagged_tff": top, "forced_bff": int(kind == "ntsc")}


def _weave(ref: list[bytes], order: str, rate: str) -> tuple[bytes, dict]:
    if len(ref) < 2 * _COUNT or any(len(frame) != _SIZE for frame in ref[:2 * _COUNT]):
        raise ValueError("Weaving requires 120 complete 256x144 yuv420p frames")
    pairs = np.frombuffer(b"".join(ref[:2 * _COUNT]), np.uint8).reshape(_COUNT, 2, _SIZE)
    woven = np.empty((_COUNT, _SIZE), np.uint8)
    first = int(order == "bff")  # scanline parity of the earlier field
    offset = 0
    for h, w in ((_H, _W), (_H // 2, _W // 2), (_H // 2, _W // 2)):
        plane = slice(offset, offset + h * w)
        inputs = pairs[:, :, plane].reshape(_COUNT, 2, h, w)
        output = woven[:, plane].reshape(_COUNT, h, w)
        output[:, first::2] = inputs[:, 0, first::2]
        output[:, 1-first::2] = inputs[:, 1, 1-first::2]
        offset += h * w
    # Check every luma scanline against its contributor before lossy coding.
    rows = np.arange(_H)
    original = pairs[:, :, :_Y].reshape(_COUNT, 2, _H, _W)
    selected = (rows % 2) ^ first
    expected = original[:, selected, rows]
    opposite = original[:, 1-selected, rows]
    if not np.array_equal(woven[:, :_Y].reshape(expected.shape), expected):
        raise ValueError("Incorrect interlaced luma row ancestry")
    encoded = _ffmpeg([
        "-f", "rawvideo", "-pixel_format", "yuv420p", "-video_size", f"{_W}x{_H}",
        "-framerate", rate, "-i", "pipe:0",
    ], [
        "-vf", f"setfield={order}", "-frames:v", str(_COUNT), "-c:v", "mpeg2video",
        "-flags", "+ilme+ildct", "-alternate_scan", "1", "-g", "12", "-bf", "2",
        "-q:v", "2", "-f", "mpeg2video",
    ], woven.tobytes())
    # A static picture may have no distinguishable rows. Keep it as a control
    # and report both errors instead of requiring an idet motion prediction.
    raw = _raw(_MPEG, "null", _COUNT, encoded)
    decoded = np.frombuffer(raw, np.uint8).reshape(_COUNT, _SIZE)[:, :_Y]
    y = decoded.reshape(expected.shape).astype(np.int16)
    return encoded, {
        "verified_luma_rows": _COUNT * _H,
        "distinct_luma_rows": int(np.any(expected != opposite, axis=2).sum()),
        "woven_luma_mae": float(np.abs(y - expected).mean()),
        "opposite_luma_mae": float(np.abs(y - opposite).mean()),
    }


_MPEG = ["-f", "mpegvideo", "-i", "pipe:0"]


def native(path: Path, kind: str, temp: Path) -> list[bytes]:
    """Reconstruct a native PAL or NTSC A deck at one picture per field."""
    if kind not in ("pal", "ntsc"):
        raise ValueError(f"Invalid native kind {kind!r}")
    return render([], path, kind, temp, "native_bwdif")[0]


def render(ref: list[bytes], path: Path, kind: str, temp: Path, recipe: str
           ) -> tuple[list[bytes], list[list[int]], str, dict]:
    """Generate delivered pictures, contributor IDs, clock and diagnostics.

    All intermediate streams fit in memory. The caller's temporary directory
    is accepted for consistency with the other benchmark renderers.
    """
    field_rate, frame_rate = _rates(kind, recipe)
    prefix, mode = recipe.split("_")
    order = "bff" if prefix == "native" else prefix
    if prefix == "native":
        fmt = "dv" if kind == "pal" else "yuv4mpegpipe"
        source = ["-f", fmt, "-i", str(path.resolve())]
        data, info = None, {}
    else:
        source = _MPEG
        data, info = _weave(ref, order, frame_rate)
    info.update(_inspect(source, data, kind, order, frame_rate))

    scale = f"scale={_W}:{_H}:flags=area"
    filters = [f"setfield={order}"]
    if mode in ("burn", "soft"):
        # Shrink native fields separately so progressive scaling does not
        # silently erase the comb before the intentional softening step.
        filters += [f"{scale}:interl=1", "setfield=prog"]
        if mode == "soft":
            filters += ["scale=128:72:flags=area", f"scale={_W}:{_H}:flags=bicubic"]
        lineage = [[i, i + 1] for i in range(0, 2 * _COUNT, 2)]
        rate = frame_rate
    else:
        parity = order
        if mode == "wrong":
            parity = "tff" if order == "bff" else "bff"
        deinterlacer = "yadif" if mode == "yadif" else "bwdif"
        cadence = "send_frame" if mode == "single" else "send_field"
        filters += [f"{deinterlacer}=mode={cadence}:parity={parity}:deint=all", scale]
        if mode == "single":
            lineage = [[i] for i in range(0, 2 * _COUNT, 2)]
            rate = frame_rate
        else:
            # Wrong parity outputs the later field of each picture first.
            lineage = [[i ^ int(mode == "wrong")] for i in range(2 * _COUNT)]
            rate = field_rate
    raw = _raw(source, ",".join(filters), len(lineage), data)
    return [raw[i:i + _SIZE] for i in range(0, len(raw), _SIZE)], lineage, rate, info
