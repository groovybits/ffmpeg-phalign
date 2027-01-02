"""Run with the combined ffmpeg-phalign build. Use --hd for the 2 GiB test."""
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def run(ff, root, inputs, options, failure=None):
    graph = "[0:v][1:v]framealign" + ("=" + options if options else "") + "[r][c]"
    cmd = [ff, "-hide_banner", "-nostdin", "-nostats", "-xerror", *inputs,
           "-filter_complex", graph, "-map", "[r]", "-map", "[c]", "-f", "null", "-"]
    result = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=90)
    if failure is not None:
        if result.returncode <= 0 or failure not in result.stderr or "stage=dispatch" in result.stderr:
            raise RuntimeError((options, failure, result.returncode, result.stderr[-700:]))
    elif result.returncode or "scope=plan" not in result.stderr:
        raise RuntimeError((options, result.returncode, result.stderr[-700:]))
    return result.stderr


def small(ff, root):
    def raw(w, h, n):
        path = root / f"{w}x{h}-{n}.yuv"
        size = w*h + 2*((w+1)//2)*((h+1)//2)
        with path.open("wb") as stream:
            stream.truncate(size*n)
        return ["-f", "rawvideo", "-pixel_format", "yuv420p", "-video_size",
                f"{w}x{h}", "-i", str(path)]

    for name in ("framealign", "avalign"):
        help_text = subprocess.check_output(
            [ff, "-hide_banner", "-h", f"filter={name}"], stderr=subprocess.STDOUT, text=True)
        if not re.search(r"buffer_mib.*default 2048\)", help_text):
            raise RuntimeError(f"{name} missing shared 2048 MiB default")

    four = raw(512, 512, 4)
    another = raw(512, 512, 5)
    odd = raw(511, 513, 4)
    # Eight 512x512 frames use exactly 3 MiB. Odd dimensions round both chroma planes up.
    run(ff, root, four*2, "buffer_mib=3")
    run(ff, root, four*2, "buffer_mib=2", "buffer_mib=2 shared")
    for inputs in (four+another, another+four, odd*2):
        run(ff, root, inputs, "buffer_mib=3", "buffer_mib=3 shared")
    run(ff, root, odd*2, "buffer_mib=4")
    run(ff, root, four*2, "buffer_mib=65536")
    for invalid in ("0", "-1", "65537"):
        run(ff, root, four*2, "buffer_mib=" + invalid, "out of range")
    run(ff, root, raw(64, 64, 2049)+four, "buffer_mib=2048", "2048 pictures per input")
    print("PASS exact budget, both overflow orders, odd chroma, range and independent frame cap")


def hd(ff, root):
    # Deterministic missing picture with subsequent presentation timestamps reset.
    inputs = ["-i", "a.mp4", "-i", "b.mp4"]
    command = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
               "testsrc2=s=1920x1080:r=30:d=10", "-filter_complex",
               "[0:v]split[a][x];[x]select='not(eq(n,100))',setpts=N[b]"]
    for side in ("a", "b"):
        command += ["-map", f"[{side}]", "-c:v", "libx264", "-threads", "4",
                    "-qp", "0", "-preset", "ultrafast", "-g", "30", "-pix_fmt", "yuv420p",
                    "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
                    "-color_trc", "bt709", "-video_track_timescale", "30000", side+".mp4"]
    subprocess.run(command, cwd=root, check=True, timeout=90)
    run(ff, root, inputs, "buffer_mib=384", "buffer_mib=384 shared")
    run(ff, root, inputs, "regional_recovery=1:buffer_mib=2048", "Regional recovery exceeds")
    log = run(ff, root, inputs, "")
    rows = [tuple(map(int, r)) for r in re.findall(r"pair=(\d+) reference=(\d+) candidate=(\d+) ", log)]
    if rows != [(i, i+(i>=100), i) for i in range(299)]:
        raise RuntimeError((len(rows), rows[:1], rows[99:102], log[-420:]))
    print("PASS 384 MiB override stopped, regional limit preserved, default returned 299 correct 1080p30 pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg", type=Path)
    parser.add_argument("--hd", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        small(args.ffmpeg.resolve(), Path(tmp))
        if args.hd:
            hd(args.ffmpeg.resolve(), Path(tmp))
