# SPDX-License-Identifier: LGPL-2.1-or-later
"""SDR control experiment with known frame origins. No alignment decisions are inferred."""
import argparse
import hashlib
import json
import re
import shutil
import statistics
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


MODEL_SHA = "e4cf8c147e1368b35497d772920bc92f98c1ad7853c1033d8a836947f427140e"
COUNT = 40
GAP = [15, 16, 17]
IDS = [i for i in range(COUNT) if i not in GAP]
KEEP = "select='not(between(n,15,17))',settb=1/25,setpts=N"
TAGS = "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"


def call(root, *cmd):
    if shutil.disk_usage(root).free < 512_000_000:
        raise RuntimeError("Quality experiment requires 512 MB free")
    run = subprocess.run(cmd, cwd=root, capture_output=True, timeout=120)
    if run.returncode:
        raise RuntimeError(f"{cmd[0]} exited {run.returncode}: {run.stderr.decode(errors='replace')[-1500:]}")
    return run.stdout


def encode(root, name, source, filters, width, height, avc=False):
    """Use at most seven compressed files, each capped at 30 MB. Verify no truncation."""
    codec = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-g", "25",
              "-x264-params", "scenecut=0:threads=1:lookahead-threads=1"]
             if avc else ["-c:v", "ffv1"])
    call(root, "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-filter_threads", "1",
         "-threads", "1", *source, "-vf", f"{filters},format=yuv420p,{TAGS}",
         "-an", "-threads", "1", "-fps_mode", "passthrough", *codec, "-fs", "30000000", name)
    info = json.loads(call(root, "ffprobe", "-v", "error", "-threads", "1", "-select_streams", "v:0",
                           "-show_entries", "stream=width,height,pix_fmt,color_range,color_space,"
                           "color_transfer,color_primaries,time_base:frame=pts", "-of", "json", name))
    expected = dict(width=width, height=height, pix_fmt="yuv420p", color_range="tv",
                    color_space="bt709", color_transfer="bt709", color_primaries="bt709",
                    time_base="1/1000")
    count = COUNT if name == "ref.mkv" else len(IDS)
    if info["streams"] != [expected] or [f["pts"] for f in info["frames"]] != list(range(0, count*40, 40)):
        raise ValueError(f"{name} has unexpected tags, dimensions, frame count or PTS: {info['streams']}")


def hashes(path):
    rows = re.findall(r"frame:(\d+)\s+pts:(\d+)\s+pts_time:[^\n]+\nlavfi.phash.hash=([\da-fA-F]{16})",
                      path.read_text())
    if [(int(i), int(pts)) for i, pts, _ in rows] != [(i, i) for i in range(len(IDS))]:
        raise ValueError(f"Incomplete or misordered phash output from {path.name}")
    return [int(value, 16) for _, _, value in rows]


def measure(root, ff, name, control=False):
    select = f"trim=end_frame={len(IDS)},settb=1/25,setpts=N" if control else KEEP
    scale = ("scale=1920:1080:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709:"
             "in_range=tv:out_range=tv,format=yuv420p")
    capture = "phash,metadata=print:key=lavfi.phash.hash:file="
    w, h = {"720p.mkv": (1280, 720), "480p.mkv": (854, 480)}.get(name, (1920, 1080))
    models = (rf"path=v1.json\:name=v1\:cambi.enc_width={w}\:cambi.enc_height={h}"
              r"\:cambi.enc_bitdepth=8|version=vmaf_v0.6.1neg\:name=neg|version=vmaf_v0.6.1\:name=legacy")
    graph = (f"[0:v]{select},{capture}ref.txt,split[r1][r2];"
             f"[1:v]{scale},settb=1/25,setpts=N,{capture}test.txt[test];"
             "[test][r1]psnr=stats_file=errors.txt:shortest=1:repeatlast=0[p];"
             f"[p][r2]libvmaf=model='{models}':n_threads=1:shortest=1:repeatlast=0:log_fmt=json:log_path=vmaf.json[out]")
    for filename in ("ref.txt", "test.txt", "errors.txt", "vmaf.json"):
        (root / filename).unlink(missing_ok=True)
    call(root, ff, "-nostdin", "-v", "error", "-xerror", "-filter_complex_threads", "1",
         "-threads", "1", "-i", "ref.mkv", "-threads", "1", "-i", name,
         "-filter_complex", graph, "-map", "[out]", "-threads", "1", "-f", "null", "-")
    bits = [(a ^ b).bit_count() for a, b in zip(hashes(root / "ref.txt"), hashes(root / "test.txt"), strict=True)]
    data = json.loads((root / "vmaf.json").read_text())
    rows = data["frames"]
    errors = [dict(re.findall(r"(\w+):(\S+)", line)) for line in (root / "errors.txt").read_text().splitlines()]
    if ([row["frameNum"] for row in rows] != list(range(len(IDS))) or
            [int(row["n"]) for row in errors] != list(range(1, len(IDS)+1))):
        raise ValueError("Metric count or order differs from the expected timeline")
    return {"frames": len(bits), "hamming_mean": statistics.mean(bits), "hamming_max": max(bits),
            "hamming_zero": bits.count(0), "vmaf": {key: statistics.mean(r["metrics"][key] for r in rows)
                     for key in ("v1", "neg", "legacy")}, "library_reported": data["version"],
            "mse": {p: statistics.mean(float(r["mse_"+p]) for r in errors) for p in "yuv"}}


def run(ff, root, model):
    content = model.read_bytes()
    if hashlib.sha256(content).hexdigest() != MODEL_SHA:
        raise ValueError("Expected the pinned VMAF 1.0.16 1080p 3H model")
    (root/"v1.json").write_bytes(content)
    report = {"source": "testsrc2, 1920x1080, 25 fps, SDR BT.709, limited 8-bit 4:2:0",
              "ffmpeg": call(root, ff, "-version").decode().splitlines()[0],
              "generator": call(root, "ffmpeg", "-version").decode().splitlines()[0],
              "models": {"v1": "vmaf_v1.0.16_3d0h", "neg": "vmaf_v0.6.1neg", "legacy": "vmaf_v0.6.1"},
              "v1_sha256": MODEL_SHA, "removed_zero_based": GAP, "source_indices": IDS,
              "matched_by": "authored source index", "profiles": {}}
    encode(root, "ref.mkv", ["-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=25:d=1.6"],
           "scale=in_color_matrix=bt601:out_color_matrix=bt709:in_range=tv:out_range=tv", 1920, 1080)
    for label, w, h in (("native", 1920, 1080), ("720p", 1280, 720), ("480p", 854, 480)):
        name = label + ".mkv"
        encode(root, name, ["-i", "ref.mkv"], KEEP + f",scale={w}:{h}:flags=lanczos:"
               "in_color_matrix=bt709:out_color_matrix=bt709:in_range=tv:out_range=tv", w, h, True)
        report["profiles"][label] = measure(root, ff, name)
    # Derive these from the very same decoded AVC pictures. Relabeling expanded
    # code values as limited deliberately simulates a range interpretation error.
    matrix = "scale=in_color_matrix=bt709:out_color_matrix=bt709:"
    for label, src, filt in (
        ("full_as_limited", "native", matrix + "in_range=tv:out_range=full"),
        ("range_corrected", "full_as_limited", matrix + "in_range=full:out_range=tv"),
        ("chroma_removed", "native", "lut=y=val:u=128:v=128"),
    ):
        encode(root, label + ".mkv", ["-i", src + ".mkv"], filt, 1920, 1080)
        report["profiles"][label] = measure(root, ff, label + ".mkv")
    report["negative_control_native_wrong_index"] = measure(root, ff, "native.mkv", control=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", type=Path, required=True, help="Patched FFmpeg with phash and libvmaf")
    parser.add_argument("--model", type=Path, required=True, help="vmaf_v1.0.16_3d0h.json (3.2.1)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or shutil.disk_usage(args.out.parent).free < 16 * 2**30 + 256 * 2**20:
        parser.error("Supply a new output path on a volume with 16 GiB free plus 256 MiB scratch")
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        result = run(args.ffmpeg.resolve(strict=True), Path(tmp), args.model)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
