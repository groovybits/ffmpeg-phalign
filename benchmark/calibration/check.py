# SPDX-License-Identifier: LGPL-2.1-or-later
"""Calibrate identical 1080p input bytes independently of the host encoder."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

N = 8
LIMIT = .01
MODEL = "e4cf8c147e1368b35497d772920bc92f98c1ad7853c1033d8a836947f427140e"
MODELS = ("path=v1.json:name=v1:cambi.enc_width=1920:cambi.enc_height=1080:cambi.enc_bitdepth=8",
          "version=vmaf_v0.6.1neg:name=neg", "version=vmaf_v0.6.1:name=legacy")


def generate(file, changed):
    """Integer-only moving ramps and edges with controlled quantization and desaturation."""
    digest = hashlib.sha256()
    with file.open("xb") as stream:
        for frame in range(N):
            for plane in range(3):
                w, h = (960, 540) if plane else (1920, 1080)
                for band in range(15):
                    phase = 17*band + 9*frame + 71*plane
                    ramp = [(x+phase) % 256 for x in range(w)]
                    if plane:
                        row = bytes(128 + (x-128)//(4 if changed else 2) for x in ramp)
                    else:
                        row = bytes(16 + ((x*219//255) // (12 if changed else 1)) *
                                    (12 if changed else 1) for x in ramp)
                    stripe = row * (h//15)
                    stream.write(stripe)
                    digest.update(stripe)
    return digest.hexdigest()


def run(tool, ffmpeg, root):
    if ffmpeg:
        args = [tool, "-nostdin", "-v", "error", "-filter_complex_threads", "1"]
        for file in ("b.yuv", "a.yuv"):
            args += ["-f", "rawvideo", "-s", "1920x1080", "-pix_fmt", "yuv420p",
                     "-threads", "1", "-i", file]
        models = "|".join(MODELS).replace(":", r"\:")
        args += ["-filter_complex", f"[0:v][1:v]libvmaf=model='{models}':n_threads=1:"
                 "log_fmt=json:log_path=run.json[q]", "-map", "[q]", "-f", "null", "-"]
    else:
        args = [tool, "-r", "a.yuv", "-d", "b.yuv", "-w", "1920", "-h", "1080",
                "-p", "420", "-b", "8", "--threads", "1", "--json", "-o", "run.json"]
        for model in MODELS:
            args += ["--model", model]
    subprocess.run(args, cwd=root, check=True, timeout=120)
    frames = json.loads((root/"run.json").read_text())["frames"]
    if [f["frameNum"] for f in frames] != list(range(N)):
        raise ValueError("Unexpected frame sequence")
    return {name: [f["metrics"][name] for f in frames] for name in ("v1", "neg", "legacy")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--ffmpeg", type=Path, help="Use this patched FFmpeg instead of vmaf on PATH")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        if shutil.disk_usage(root).free < 256 * 2**20:
            raise SystemExit("Calibration needs 256 MiB free")
        data = args.model.read_bytes()
        if hashlib.sha256(data).hexdigest() != MODEL:
            raise SystemExit("Wrong model")
        (root/"v1.json").write_bytes(data)
        hashes = [generate(root/name, flag) for name, flag in (("a.yuv", False), ("b.yuv", True))]
        scores = run(args.ffmpeg.resolve(strict=True) if args.ffmpeg else "vmaf", bool(args.ffmpeg), root)
        print(json.dumps(dict(hashes=hashes, scores=scores), indent=2, allow_nan=False))
        baseline = json.loads(Path(__file__).with_name("expected.json").read_text())
        if hashes != baseline["hashes"]:
            raise SystemExit("Test inputs changed")
        for name, values in scores.items():
            if not all(math.isfinite(x) and abs(x-y) <= LIMIT
                       for x, y in zip(values, baseline["scores"][name], strict=True)):
                raise SystemExit(f"{name} drift exceeds {LIMIT} points")


if __name__ == "__main__":
    main()
