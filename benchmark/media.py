# SPDX-License-Identifier: LGPL-2.1-or-later
"""Build short, traceable deliveries. Index pictures in display order throughout."""
import hashlib
import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np

N = 120
SIZE = 256 * 144 * 3 // 2
CLOCK = "30000/1001"
CASES = (
    "identity", "avc", "crushed", "hevc10", "downscale", "ticker", "levels",
    "drop_one", "gap_48", "head_trim", "ad_insert", "freeze", "replay", "blackout",
    "half_rate", "30_to_25", "pulldown_32", "variable_pts", "clock_drift",
    "linear_2x", "motion_2x", "weak_mix", "unrelated",
)


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def room(folder, floor):
    # Reserve another 256 MiB for the two small inputs, encodes and verification.
    ensure(shutil.disk_usage(folder).free >= floor + 256 * 2**20,
           "Insufficient free space for the requested floor and one case")


def source(row, cache, tmp, offline, floor):
    name = row["file"]
    ensure(Path(name).name == name and not name.startswith("-"), "Unsafe source name")
    local = cache / name if cache else None
    if not local or not local.is_file():
        ensure(not offline and row["track"] == "core", "Missing cached input: " + name)
        room(tmp, floor)
        local = tmp / name
        opts = ["--range", f"0-{row['bytes']-1}"] if row.get("prefix") else []
        subprocess.run(["curl", "--disable", "--proto", "=https", "--proto-redir", "=https",
                        "--fail", "--silent", "--show-error", "--location", "--max-time", "180",
                        "--max-filesize", str(row["bytes"]), *opts, "--output", local,
                        "--url", row["url"]], timeout=190, check=True)
    ensure(local.stat().st_size == row["bytes"] and sha(local) == row["sha256"],
           "Source length or SHA-256 mismatch: " + name)
    return local


def ff(*args, data=None):
    p = subprocess.run(["ffmpeg", "-nostdin", "-n", "-v", "error", "-xerror",
                        "-threads", "1", "-filter_threads", "1", "-protocol_whitelist",
                        "file,pipe", *args], input=data, stdout=subprocess.PIPE, timeout=120)
    p.check_returncode()
    return p.stdout


def chunks(data, n):
    ensure(len(data) == n * SIZE, f"Expected {n} pictures, got {len(data)/SIZE}")
    return [data[i:i+SIZE] for i in range(0, len(data), SIZE)]


def decode(path, n, normalize=False):
    vf = ("scale=256:144:force_original_aspect_ratio=decrease:force_divisible_by=4:"
          "flags=area:out_range=tv,pad=256:144:(ow-iw)/2:(oh-ih)/2:black,setsar=1,"
          if normalize else "")
    return chunks(ff("-i", path, "-map", "0:v:0", "-an", "-vf", vf+"format=yuv420p",
                     "-frames:v", str(n), "-fps_mode", "passthrough", "-threads", "1",
                     "-f", "rawvideo", "-"), n)


def raw_input(rate):
    return ["-f", "rawvideo", "-s", "256x144", "-pix_fmt", "yuv420p", "-r", rate, "-i", "pipe:0"]


def filter_raw(frames, vf, n, rate=CLOCK):
    return chunks(ff(*raw_input(rate), "-vf", vf, "-frames:v", str(n), "-fps_mode",
                     "passthrough", "-pix_fmt", "yuv420p", "-threads", "1", "-f", "rawvideo",
                     "-", data=b"".join(frames)), n)


def pts_expr(times, start=0):
    if len(times) == 1:
        return str(times[0])
    k = len(times) // 2
    return f"if(lt(N,{start+k}),{pts_expr(times[:k], start)},{pts_expr(times[k:], start+k)})"


def encode(frames, rate, path, recipe, pts=None):
    gop = {"crushed": 120, "drop_one": 12, "ticker": 15, "gap_48": 60,
           "pulldown_32": 48, "variable_pts": 96}.get(recipe, 30)
    codec = ["libx264", "-preset", "veryfast", "-crf", "38" if recipe == "crushed" else "24",
             "-x264-params", f"keyint={gop}:scenecut=0:bframes=3:threads=1"]
    if recipe == "identity":
        codec = ["ffv1", "-level", "3"]
    elif recipe == "hevc10":
        codec = ["libx265", "-pix_fmt", "yuv420p10le", "-preset", "ultrafast",
                 "-x265-params", "log-level=error:pools=none:frame-threads=1:keyint=60:crf=28"]
    timing = [] if pts is None else ["-vf", f"settb=1/1000,setpts='{pts_expr(pts)}'",
                                     "-enc_time_base:v", "1:1000"]
    ff(*raw_input(rate), "-an", "-fps_mode", "passthrough", "-threads", "1",
       "-c:v", *codec, *timing, path, data=b"".join(frames))
    probe = subprocess.check_output(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                                     "-select_streams", "v:0", "-show_entries",
                                     "frame=pts:stream=time_base,pix_fmt,codec_name", "-of", "json",
                                     "-threads", "1", path], timeout=45)
    meta = json.loads(probe)
    expected = pts if pts is not None else [round(1000*i/Fraction(rate)) for i in range(len(frames))]
    stamps = [f["pts"] for f in meta["frames"]]
    stream = meta["streams"][0]
    ensure(stream["time_base"] == "1/1000" and len(stamps) == len(expected)
           and all(a < b for a, b in zip(stamps, stamps[1:])), "Invalid presentation clock")
    ensure(all(abs(a-b) <= (0 if pts else 1) for a, b in zip(stamps, expected)), "PTS changed")
    if recipe == "hevc10":
        ensure(stream["pix_fmt"] == "yuv420p10le", "HEVC lost precision")
    return stamps


def mix(a, b, weight):
    x, y = (np.frombuffer(f, np.uint8).astype(np.uint16) for f in (a, b))
    return (((100-weight)*x + weight*y + 50)//100).astype(np.uint8).tobytes()


def progressive(ref, case, other=None):
    """Return raw B, lineage, A rate, B rate, optional B timestamps, first post-edit index."""
    ids = list(range(N))
    left = right = CLOCK
    pts = boundary = None
    if case == "drop_one":
        del ids[59]
        boundary = 59
    elif case == "gap_48":
        del ids[36:84]
        boundary = 36
    elif case == "head_trim":
        ids = ids[31:]
        boundary = 0
    elif case == "ad_insert":
        ids[48:48] = [None]*24
        boundary = 72
    elif case == "freeze":
        ids[51:63] = [50]*12
        boundary = 63
    elif case == "replay":
        ids[72:72] = ids[24:48]
        boundary = 96
    elif case == "blackout":
        ids[48:72] = [None]*24
        boundary = 72
    elif case == "half_rate":
        left = "60000/1001"
        ids = ids[::2]
    elif case == "30_to_25":
        left, right = "30", "25"
        ids = [(j*6+2)//5 for j in range(100)]
    elif case == "pulldown_32":
        left, right = "24000/1001", "60000/1001"
        ids = [j*2//5 for j in range(300)]
    elif case == "variable_pts":
        ids = ids[:30] + ids[30:70:2] + [i for i in ids[70:100] if i % 3] + ids[100:]
        pts = [83+round(1000*i/Fraction(left)) for i in ids]
    elif case == "clock_drift":
        left, right = "24", "25"
    elif case == "unrelated":
        ids = [None]*N
    elif case in ("linear_2x", "motion_2x"):
        left, right = "24", "48"
        lineage = [[i//2] if i%2 == 0 else [i//2, i//2+1] for i in range(2*N-1)]
        if case == "linear_2x":
            data = [ref[g[0]] if len(g) == 1 else mix(ref[g[0]], ref[g[1]], 50)
                    for g in lineage]
        else:
            data = filter_raw(ref, "tpad=stop_mode=clone:stop=3,minterpolate=fps=48:"
                              "mi_mode=mci:mb_size=16:search_param=8:me=epzs:scd=none",
                              len(lineage), left)
        ensure(data[::2] == ref, "2x interpolation displaced an original anchor")
        return data, lineage, left, right, None, None
    elif case not in CASES:
        raise ValueError(case)
    lineage = [[i] if i is not None else [] for i in ids]
    black = bytes([16]) * (256*144) + bytes([128]) * (SIZE//3)
    data = [ref[i] if i is not None else (black if case == "blackout" else other[j])
            for j, i in enumerate(ids)]
    if case == "weak_mix":
        for i in range(8, N-1, 5):
            data[i] = mix(ref[i], ref[i+1], 12)
            lineage[i] = [i, i+1]
    if case == "downscale":
        data = filter_raw(data, "scale=128:72:flags=area,scale=256:144:flags=bicubic", N)
    if case == "ticker":
        data = filter_raw(data, "drawbox=x=204:y=8:w=40:h=18:color=white@0.8:t=fill,"
                          "drawbox=x=0:y=120:w=256:h=24:color=navy:t=fill", N)
        for i, frame in enumerate(data):
            plane = bytearray(frame)
            y = np.frombuffer(plane, np.uint8, 256*144).reshape(144, 256)
            y[127:136, ((np.arange(256)+3*i) % 31 < 20)] = 214
            data[i] = bytes(plane)
    if case == "levels":
        data = filter_raw(data, "eq=brightness=0.06:contrast=0.88:saturation=0.65", N)
    return data, lineage, left, right, pts, boundary
