# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check the Rust file matcher against both outputs of the FFmpeg framealign filter."""
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


FLAGS = (
    "--phash mean64 --temporal --sadd --check-mixes --recover-overlays --texture "
    "--blend-guard --context --guard-chroma --guard-replays --file-recovery --trace-gaps"
).split()
OPTIONS = (
    "texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1:"
    "file_recovery=1:trace_gaps=1"
)
PAIR = (
    r"pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) "
    r"reference_pts=(-?\d+) candidate_pts=(-?\d+) steps=(\d+),(\d+),(\d+)"
)
HINT = (
    r"gap_hint reference=(\d+) candidate=(\d+) distance=(\d+) tier=(\d+) "
    r"scene_peer=(\d+) scope=(\d+) steps=(\d+),(\d+),(\d+) "
    r"phase_milli=(\d+) center_sad=(\d+) ring_sad=(\d+) "
    r"reference_pts=(-?\d+) candidate_pts=(-?\d+) scored=0"
)


def _invoke(command, allowed=(0,), env=None):
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                env=env, timeout=120)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{command[0]} timed out after {exc.timeout}s") from exc
    if result.returncode not in allowed:
        detail = result.stderr.decode(errors="replace")[-3000:]
        raise RuntimeError(f"{command[0]} exited {result.returncode}\n{detail}")
    return result


def _check(label, actual, expected):
    if actual != expected:
        raise RuntimeError(f"{label}: expected {expected!r}, got {actual!r}")


def _verify(log, report, outputs, raw):
    pairs = report["pairs"]
    steps = report["matched_steps"]
    counts = [len(raw[0]), len(raw[1]), len(pairs)]
    _check("CLI frame counts", [report[k + "_count"] for k in ("left", "right", "matched")], counts)
    _check("CLI step count", len(steps), len(pairs))
    summary = re.findall(r"framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)", log)
    _check("filter frame counts", [list(map(int, row)) for row in summary], [counts])
    pts = [report[k + "_timing"]["pts_us"] for k in ("left", "right")]
    _check("CLI timestamp counts", list(map(len, pts)), counts[:2])

    def check_times(label, i, j, left, right):
        if not (0 <= i < counts[0] and 0 <= j < counts[1]):
            raise RuntimeError(f"{label} out of bounds: {(i, j)} for {counts[:2]}")
        # Both paths normalize each MKV origin. Filter logs use the input link's ms ticks.
        _check(f"{label} PTS (us)", [left * 1000, right * 1000], [pts[0][i], pts[1][j]])

    rows = re.findall(PAIR, log)
    _check("filter pair count", len(rows), len(pairs))
    result = []
    for k, row in enumerate(rows):
        n, i, j, bits, left, right, *stride = map(int, row)
        _check(f"pair {k} index, map and distance", [n, i, j, bits], [k, *pairs[k]])
        _check(f"pair {k} steps", stride, steps[k])
        check_times(f"pair {k}", i, j, left, right)
        if result and (i <= result[-1][0] or j <= result[-1][1]):
            raise RuntimeError(f"non-increasing pair {k}: {result[-1]} then {(i, j)}")
        result.append((i, j))

    hints = report["gap_hints"]
    _check("CLI gap hints scored", hints["scored"], False)
    _check("filter gap hint summary", re.findall(r"gap_hints=(\d+) scored=0", log),
           [str(len(hints["rows"]))])
    records = re.findall(HINT, log)
    _check("filter gap hint count", len(records), len(hints["rows"]))
    for k, row in enumerate(records):
        *values, left, right = map(int, row)
        _check(f"gap hint {k}", values, hints["rows"][k])
        check_times(f"gap hint {k}", *values[:2], left, right)

    for side, path in enumerate(outputs):
        with path.open("rb") as stream:
            for k, pair in enumerate(result):
                frame = raw[side][pair[side]]
                if stream.read(len(frame)) != frame:
                    raise RuntimeError(f"pin {side} pixel mismatch at pair {k}, input frame {pair[side]}")
            if stream.read(1):
                raise RuntimeError(f"pin {side} has extra output after {len(pairs)} pairs")
    return result


def run(cli: Path, ff: Path, profile: str, paths: list[Path],
        raw: list[list[bytes]], temp: Path) -> list[tuple[int, int]]:
    """Return ordered pairs for two local 1/1000 MKVs with decoded YUV420p truth."""
    if profile not in ("beta2", "regional"):
        raise ValueError(f"unknown matcher profile {profile!r}")
    if len(paths) != 2 or len(raw) != 2 or not all(raw):
        raise ValueError("expected two clips and two nonempty decoded frame lists")
    paths = [p.resolve(strict=True) for p in paths]
    ff = ff.resolve(strict=True)
    flags = FLAGS + (["--regional-recovery"] if profile == "regional" else [])
    options = OPTIONS + (":regional_recovery=1" if profile == "regional" else "")
    proc = _invoke([cli.resolve(strict=True), *flags, *paths], allowed=(0, 2),
                   env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
    report = json.loads(proc.stdout)
    _check("CLI exit code", proc.returncode, 0 if report["pairs"] else 2)
    cmd = [ff, "-nostdin", "-nostats", "-hide_banner", "-xerror", "-filter_complex_threads", "1"]
    for path in paths:
        cmd += ["-protocol_whitelist", "file,pipe", "-threads", "1", "-i", path]
    cmd += ["-filter_complex", f"[0:v:0][1:v:0]framealign={options}[a][b]"]
    with TemporaryDirectory(dir=temp) as folder:
        outputs = [Path(folder) / f"{name}.raw" for name in "ab"]
        for name, path in zip("ab", outputs):
            cmd += ["-map", f"[{name}]", "-fps_mode", "passthrough", "-enc_time_base", "filter",
                    "-threads", "1", "-c:v", "rawvideo", "-pix_fmt", "yuv420p", "-f", "rawvideo", path]
        log = _invoke(cmd).stderr.decode(errors="replace")
        return _verify(log, report, outputs, raw)
