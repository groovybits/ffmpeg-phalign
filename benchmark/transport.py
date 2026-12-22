#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Supplementary SD transport audit. Progressive frames are retimed, never interpolated.
A is the full 48-picture sequence. B omits source pictures 21 through 25.
Compare both matchers independently to that edit, then compare their decisions.
Exit 1 on a parity discrepancy. A shared refusal is recorded with null scores
on odd or mixed dimensions. Accuracy and admission remain separate from parity.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import compare
from media import ensure, room, sha

N, START, STOP = 48, 21, 26
# name, height of full raster, active width after crop, B width, display aspect
CASES = (
    ("ntsc_d1", 480, 720, 720, "4:3"),
    ("ntsc_704", 480, 720, 704, "4:3"),
    ("ntsc_crop", 480, 704, 704, "4:3"),
    ("ntsc_half_d1", 480, 720, 352, "4:3"),
    ("pal_d1", 576, 720, 720, "16:9"),
    ("pal_544", 576, 720, 544, "16:9"),
    ("pal_half_d1", 576, 720, 352, "4:3"),
    ("ntsc_sif", 240, 720, 352, "4:3"),
    ("ntsc_svcd", 480, 720, 480, "4:3"),
    ("ntsc_square", 480, 720, 640, "4:3"),
    ("ntsc_486", 486, 720, 720, "4:3"),
    ("pal_sif", 288, 720, 352, "4:3"),
    ("pal_svcd", 576, 720, 480, "4:3"),
    ("pal_704", 576, 720, 704, "4:3"),
    ("pal_square", 576, 720, 768, "4:3"),
    ("ntsc_crop_both", 480, 704, 704, "4:3"),
    ("avc_odd_crop", 480, 719, 719, "4:3"),
)
INPUT = ["-protocol_whitelist", "file,pipe", "-threads", "1", "-i"]
RAW = ["-fps_mode", "passthrough", "-threads", "1", "-c:v", "rawvideo",
       "-f", "rawvideo", "-fs", str(64 << 20)]


def encode(src, path, case, edited, mixed=False, *, kernel=None, cuts=None):
    ensure(kernel in (None, 'lanczos', 'bilinear'), 'Unexpected scaler')
    flags = ':flags='+kernel if kernel else ""
    _, h, crop, width, dar = case
    odd = crop % 2
    if mixed and not edited:
        width = 720
    fmt = "yuv444p" if odd else "yuv420p"
    avc = edited or odd
    codec = (["libx264", "-preset", "veryfast", "-crf", "23", "-sc_threshold", "0"]
             if avc else ["mpeg2video", "-q:v", "4"])
    rate, step, gop = ("25/1", 3600, 12) if h in (288, 576) else ("30000/1001", 3003, 15)
    start = 7 if edited else 3
    # Optional half-open source intervals for supplementary edit controls.
    if cuts is None:
        cuts = [(START, STOP)] if edited else []
    ensure((edited or not cuts) and all(type(i) is int and type(j) is int and 0 <= i < j <= N
           for i, j in cuts) and all(x[1] <= y[0] for x, y in zip(cuts, cuts[1:])),
           "Invalid deletion intervals")
    count = N - sum(j-i for i, j in cuts)
    ensure(count > 0, "Empty delivery")
    vf = [f"trim=end_frame={N}"]
    if cuts:
        removed = "+".join(f"between(n,{i},{j-1})" for i, j in cuts)
        vf.append(f"select='not({removed})'")
    vf.extend([f"scale=720:{h}{flags}", f"format={fmt}"])
    apply_crop = edited or case[0] == "ntsc_crop_both"
    if apply_crop and crop < 720:
        vf.append(f"crop={crop}:{h-odd}:{(720-crop)//2}:0:exact=1")
    if width != (crop if apply_crop else 720):
        vf.append(f"scale={width}:{h-odd}{flags}")
    vf += [f"setdar={dar.replace(':','/')}:max=65535", "settb=1/90000", f"setpts=N*{step}"]
    progress = compare._invoke([
        "ffmpeg", "-nostdin", "-n", "-v", "error", "-xerror", "-filter_threads", "1",
        "-progress", "pipe:1", *INPUT, src, "-map", "0:v:0", "-vf", ",".join(vf),
        "-fps_mode", "cfr", "-r", rate, "-frames:v", str(count), "-threads", "1",
        "-c:v", *codec, "-bf", "2", "-g", str(gop), "-output_ts_offset", str(start),
        "-muxdelay", "0", "-f", "mpegts", "-fs", str(8 << 20), path,
    ]).stdout
    stats = dict(line.split(b"=", 1) for line in progress.splitlines() if b"=" in line)
    ensure(stats[b"dup_frames"] == stats[b"drop_frames"] == b"0", "CFR changed frame lineage")
    probe = json.loads(compare._invoke([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "frame=pts:stream=width,height,time_base,codec_name,pix_fmt,sample_aspect_ratio,"
        "display_aspect_ratio,r_frame_rate:format=format_name", "-of", "json", *INPUT, path,
    ]).stdout)
    stream = probe["streams"][0]
    pts = [f["pts"] for f in probe["frames"]]
    ensure(probe["format"]["format_name"] == "mpegts" and stream["time_base"] == "1/90000"
           and pts == [start * 90000 + i * step for i in range(count)], "Unexpected TS clock")
    ensure((stream["width"], stream["height"]) == (width, h-odd) and stream["r_frame_rate"] == rate
           and stream["display_aspect_ratio"] == dar and stream["pix_fmt"] == fmt
           and stream["codec_name"] == ("h264" if avc else "mpeg2video"), "Unexpected SD format")
    stream.pop("side_data_list", None)
    return dict(stream, first_pts=pts[0], step=step, frames=count, sha256=sha(path))


def pixels(path, meta):
    w, h = meta["width"], meta["height"]
    size = w * h + 2 * ((w+1)//2) * ((h+1)//2)
    hashes = []
    with path.open("rb") as f:
        while frame := f.read(size):
            ensure(len(frame) == size, "Partial raw picture")
            hashes.append(hashlib.sha256(frame).digest())
    path.unlink()
    return hashes


def score(pairs, truth):
    correct = len(set(pairs) & truth)
    return dict(correct=correct, wrong=len(pairs)-correct, missed=len(truth)-correct)


def audit(cli, ff, regional, paths, streams, truth, tmp, *, capture=None):
    flags = compare.FLAGS + (["--regional-recovery"] if regional else [])
    opts = compare.OPTIONS + (":regional_recovery=1" if regional else "")
    proc = compare._invoke([cli, *flags, *paths], allowed=(0, 1, 2),
                           env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)))
    admission = {"cli": "admitted", "filter": "admitted"}
    if proc.returncode == 1:
        reasons = ("regional recovery requires equal picture sizes", "no regional Y4M width")
        reason = next((msg for msg in reasons if msg.encode() in proc.stderr), None)
        ensure(regional and reason, "Unexpected CLI error")
        admission["cli"] = reason
    report = json.loads(proc.stdout) if proc.returncode != 1 else None
    command = [ff, "-nostdin", "-nostats", "-hide_banner", "-xerror", "-filter_complex_threads", "1"]
    for path in paths:
        command.extend([*INPUT, path])
    command += ["-filter_complex", f"[0:v:0][1:v:0]framealign={opts}[a][b]"]
    # framealign accepts 4:2:0. Only the AVC 4:4:4 diagnostic negotiates conversion.
    pin_fmt = "yuv420p" if streams[0]["pix_fmt"] == "yuv444p" else "+yuv420p"
    for pin in "ab":
        command += ["-map", f"[{pin}]", "-enc_time_base", "filter", *RAW,
                    "-pix_fmt", pin_fmt, tmp / pin]
    # FFmpeg returns AVERROR(EINVAL) on geometry refusal. Still require its diagnostic.
    filtered = compare._invoke(command, allowed=(0, 234, -22, 4294967274))
    log = filtered.stderr.decode(errors="replace")
    if filtered.returncode:
        reason = "Regional recovery needs equal even sizes"
        ensure(regional and reason in log, "Unexpected filter error")
        admission["filter"] = reason
    rows = [list(map(int, m)) for m in re.findall(compare.PAIR, log)]
    a = [tuple(p[:2]) for p in report["pairs"]] if report else []
    b = [tuple(p[1:3]) for p in rows]
    lengths = [s["frames"] for s in streams]
    for pairs in (a, b):
        ensure(all(0 <= i < lengths[0] and 0 <= j < lengths[1] for i, j in pairs),
               "Out-of-range pair")
    result = dict(admission=admission, pin_format=pin_fmt.lstrip("+"),
                  cli=score(a, truth) if report else None,
                  filter=score(b, truth) if not filtered.returncode else None)
    if not report or filtered.returncode:
        result["issues"] = {"admission": int(bool(report) != (filtered.returncode == 0))}
        return result
    summary = re.findall(r"framealign reference_count=(\d+) candidate_count=(\d+) matched=(\d+)", log)
    issues = {
        "cli_counts": int([report[k] for k in ("left_count", "right_count", "matched_count")]
                          != [*lengths, len(a)] or proc.returncode != (0 if a else 2)
                          or len(report["matched_steps"]) != len(a)),
        "filter_counts": int([list(map(int, m)) for m in summary] != [[*lengths, len(b)]]),
        "pair_numbers": sum(r[0] != n for n, r in enumerate(rows)),
        "indices": len(set(a) ^ set(b)),
        "nonmonotone": sum(i >= k or j >= l for pairs in (a, b)
                           for (i, j), (k, l) in zip(pairs, pairs[1:])),
    }
    # A different map is one issue. Compare distances and steps only on shared indices.
    distances = dict(zip(a, (p[2] for p in report["pairs"])))
    steps = dict(zip(a, report["matched_steps"]))
    diffs = [[*ij, distances[ij], r[3]] for ij, r in zip(b, rows)
             if ij in distances and distances[ij] != r[3]]
    issues["distance"] = len(diffs)
    issues["steps"] = sum(steps.get(ij) != r[6:] for ij, r in zip(b, rows) if ij in distances)
    for side, (name, pin, path, meta) in enumerate(zip(("left", "right"), "ab", paths, streams)):
        # FFmpeg normalizes each TS origin before either matcher sees the frames.
        ticks = [n * meta["step"] for n in range(lengths[side])]
        us = [(t * 1000000 + 45000) // 90000 for t in ticks]
        cli_pts = report[name + "_timing"]["pts_us"] or []
        issues[name + "_cli_us"] = abs(len(cli_pts)-len(us)) + sum(x != y for x, y in zip(cli_pts, us))
        issues[name + "_filter_ticks"] = sum(r[4+side] != ticks[r[1+side]] for r in rows)
        # Check each output against its own decoder and selected input index, even on mapping drift.
        compare._invoke([ff, "-nostdin", "-v", "error", "-xerror", *INPUT, path, "-map", "0:v:0",
                         *RAW, "-pix_fmt", pin_fmt, tmp / "decode"])
        source = pixels(tmp / "decode", meta)
        ensure(len(source) == lengths[side], "Unexpected decode length")
        output = pixels(tmp / pin, meta)
        issues[name + "_pixels"] = abs(len(output)-len(b)) + sum(
            frame != source[pair[side]] for frame, pair in zip(output, b))
    if capture is not None:
        capture.update(report)
    return dict(**result, issues=issues,
                cli_only=sorted(set(a)-set(b)), filter_only=sorted(set(b)-set(a)),
                distance_examples=diffs[:3])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("beta2", "regional"):
        parser.add_argument("--" + name, type=Path, nargs=2, metavar=("CLI", "FF"), required=True)
    parser.add_argument("--floor-gib", type=int, default=16)
    args = parser.parse_args()
    src = args.input.resolve(strict=True)
    locked = json.loads(Path(__file__).with_name("sources.json").read_text())
    source_hash = sha(src)
    row = next((s for s in locked if s["kind"] == "progressive" and s["split"] != "reserve" and s["track"] == "core"
                and s["bytes"] == src.stat().st_size and s["sha256"] == source_hash), None)
    ensure(row and args.floor_gib >= 0, "Require a locked progressive source and nonnegative floor")
    profiles = {name: [p.resolve(strict=True) for p in getattr(args, name)]
                for name in ("beta2", "regional")}
    out = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    ensure(not out.exists(), "Output already exists")
    versions = {tool: compare._invoke([tool, "-version"]).stdout.decode().splitlines()[0]
                for tool in ("ffmpeg", "ffprobe")}
    result = dict(source=row["id"], source_sha256=row["sha256"], split=row["split"], tools=versions,
                  cut_start=START, cut_stop_exclusive=STOP, profiles={
                      k: [sha(p) for p in v] for k, v in profiles.items()}, cases={})
    mapping = {(i, i if i < START else i-(STOP-START)) for i in range(N) if not START <= i < STOP}
    failed = False
    # Keep incompatible geometry visible without resizing on behalf of either matcher.
    mixed_names = {"ntsc_704", "ntsc_crop", "ntsc_half_d1", "pal_544"}
    cases = [(case, False) for case in CASES] + [
        (case, True) for case in CASES if case[0] in mixed_names]
    for case, mixed in cases:
        room(out.parent, args.floor_gib * 2**30)
        with TemporaryDirectory(dir=out.parent) as folder:
            tmp = Path(folder).resolve()
            paths = [tmp / "a.ts", tmp / "b.ts"]
            streams = [encode(src, p, case, side, mixed) for side, p in enumerate(paths)]
            key = case[0] + ("_mixed" if mixed else "")
            diagnostic = mixed or case[2] % 2 == 1
            record = result["cases"][key] = dict(streams=streams, diagnostic=diagnostic,
                                                 b_crop_width=case[2] if case[2] < 720 else None)
            for name, (cli, ff) in profiles.items():
                record[name] = {}
                for direction, sign in (("ab", 1), ("ba", -1)):
                    truth = {pair[::sign] for pair in mapping}
                    with TemporaryDirectory(dir=tmp) as scratch:
                        report = audit(cli, ff, name == "regional", paths[::sign],
                                       streams[::sign], truth, Path(scratch))
                    failed |= any(report["issues"].values()) or (not diagnostic and report["cli"] is None)
                    record[name][direction] = report
    result["parity_passed"] = not failed
    with out.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
