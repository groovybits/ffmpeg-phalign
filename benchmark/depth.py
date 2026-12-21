# SPDX-License-Identifier: LGPL-2.1-or-later
"""Diagnose 10-bit negotiation separately from the strict, normalized parity gate."""
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from compare import FLAGS, OPTIONS, PAIR, _check, _invoke


def _probe(path):
    proc = _invoke(["ffprobe", "-v", "error", "-threads", "1", "-protocol_whitelist",
                    "file,pipe", "-select_streams", "v:0", "-show_entries",
                    "stream=codec_name,pix_fmt,time_base:frame=pts", "-of", "json", path])
    data = json.loads(proc.stdout)
    video, = data["streams"]
    _check("depth input time base", video["time_base"], "1/1000")
    pts = [row["pts"] for row in data["frames"]]
    if not pts or any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError("depth audit requires nonempty increasing input PTS")
    return video, pts


def _cli(cli, ff, regional, paths, counts, high_side=None):
    flags = FLAGS + (["--regional-recovery"] if regional else [])
    proc = _invoke([cli, *flags, *paths], allowed=(0, 1, 2),
                   env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
    if proc.returncode == 1:
        err = proc.stderr.decode(errors="replace").strip()
        if regional and high_side is not None:
            side = ("reference", "candidate")[high_side]
            if err == f"framealign: {side}: regional recovery requires fixed-size limited-range yuv420p":
                # An explicit format refusal has no map. Never count this as zero differences.
                return None
        raise RuntimeError(f"depth audit CLI failed: {err}")
    data = json.loads(proc.stdout)
    pairs = data["pairs"]
    _check("depth CLI exit", proc.returncode, 0 if pairs else 2)
    _check("depth CLI counts", [data[k + "_count"] for k in ("left", "right", "matched")],
           [*counts, len(pairs)])
    left, right = [data[k + "_timing"]["pts_us"] for k in ("left", "right")]
    _check("depth CLI clocks", [len(left), len(right)], counts)
    return _map([(i, j, bits, left[i], right[j]) for i, j, bits in pairs], counts)


def _graph(ff, regional, paths, counts, force):
    cmd = [ff, "-nostdin", "-nostats", "-hide_banner", "-xerror", "-filter_complex_threads", "1"]
    for path in paths:
        cmd += ["-protocol_whitelist", "file,pipe", "-threads", "1", "-i", path]
    inputs = ("[0:v:0]format=yuv420p[r];[1:v:0]format=yuv420p[c];[r][c]"
              if force else "[0:v:0][1:v:0]")
    options = OPTIONS + (":regional_recovery=1" if regional else "")
    cmd += ["-filter_complex", f"{inputs}framealign={options}[a][b]", "-map", "[a]",
            "-map", "[b]", "-threads", "1", "-f", "null", "-"]
    log = _invoke(cmd).stderr.decode(errors="replace")
    rows = re.findall(PAIR, log)
    summary = re.findall(r"framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)", log)
    _check("depth graph counts", [list(map(int, row)) for row in summary], [[*counts, len(rows)]])
    pairs = []
    for n, row in enumerate(rows):
        k, i, j, bits, left, right, *_ = map(int, row)
        _check("depth graph row", k, n)
        pairs.append((i, j, bits, left * 1000, right * 1000))
    return _map(pairs, counts)


def _map(rows, counts):
    result = {}
    prev_i = prev_j = -1
    for i, j, distance, left, right in rows:
        if not (prev_i < i < counts[0] and prev_j < j < counts[1] and 0 <= distance <= 64):
            raise ValueError(f"invalid depth map row {(i, j, distance)}")
        result[i, j] = (distance, left, right)
        prev_i, prev_j = i, j
    return result


def _diff(cli, graph):
    if cli is None:
        return None
    shared = cli.keys() & graph.keys()
    return {
        "cli_pairs": len(cli), "graph_pairs": len(graph), "shared": len(shared),
        "cli_only": len(cli) - len(shared), "graph_only": len(graph) - len(shared),
        "distance_differences": sum(cli[key][0] != graph[key][0] for key in shared),
        "pts_differences": sum(cli[key][1:] != graph[key][1:] for key in shared),
    }


def audit(cli: Path, ff: Path, profile: str, paths: list[Path], temp: Path) -> dict:
    """Compare native and explicitly converted inputs. Count PTS/distance on shared pairs."""
    if profile not in ("beta2", "regional"):
        raise ValueError(f"unknown depth profile {profile!r}")
    cli, ff = cli.resolve(strict=True), ff.resolve(strict=True)
    paths = [p.resolve(strict=True) for p in paths]
    streams, clocks = zip(*(_probe(p) for p in paths))
    formats = [s["pix_fmt"] for s in streams]
    _check("depth inputs", sorted(formats), ["yuv420p", "yuv420p10le"])
    high = formats.index("yuv420p10le")
    regional = profile == "regional"
    report = {"profile": profile, "inputs": list(streams)}
    with TemporaryDirectory(dir=temp) as folder:
        normalized = paths.copy()
        normalized[high] = Path(folder) / "converted.mkv"
        _invoke(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-copyts", "-threads", "1",
                 "-filter_threads", "1", "-protocol_whitelist", "file,pipe", "-i", paths[high],
                 "-map", "0:v:0", "-vf", "format=yuv420p", "-fps_mode", "passthrough",
                 "-enc_time_base:v", "1:1000", "-threads", "1", "-c:v", "ffv1", normalized[high]])
        stream, pts = _probe(normalized[high])
        _check("depth control format", stream["pix_fmt"], "yuv420p")
        _check("depth control PTS", pts, clocks[high])
        for label, order in (("forward", 1), ("reverse", -1)):
            counts = [len(t) for t in clocks[::order]]
            native = _cli(cli, ff, regional, paths[::order], counts, formats[::order].index("yuv420p10le"))
            control = _cli(cli, ff, regional, normalized[::order], counts)
            auto = _graph(ff, regional, paths[::order], counts, False)
            forced = _graph(ff, regional, paths[::order], counts, True)
            report[label] = {
                "native_cli": "requires_yuv420p" if native is None else "ok",
                "native_graph_pairs": len(auto), "forced_graph_pairs": len(forced),
                "native_vs_auto": _diff(native, auto),
                "native_vs_forced": _diff(native, forced),
                "normalized_vs_auto": _diff(control, auto),
                "normalized_vs_forced": _diff(control, forced),
            }
    return report
