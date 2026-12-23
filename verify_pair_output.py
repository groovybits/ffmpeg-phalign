#!/usr/bin/env python3
"""Test output contracts with local, generated Y4M + PCM. No packages or downloads."""
import hashlib
import json
import os
from pathlib import Path
from random import Random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave


def generate():
    rng = Random(77)

    def picture():
        rows = (b"".join(bytes([rng.randrange(25, 230)]) * 8 for _ in range(24)) for _ in range(16))
        return b"".join(row * 8 for row in rows) + bytes([128]) * (192 * 64)

    frames = [picture() for _ in range(60)]
    clips = {
        "master": frames,
        "lead": [picture(), picture()] + frames,
        "gap": frames[:21] + frames[26:],
        "tail": frames[:53],
        "empty": [bytes([64]) * (192 * 128) + bytes([128]) * (192 * 64)] * 8,
    }
    for name, pics in clips.items():
        with open(name + ".y4m", "wb") as f:
            f.write(b"YUV4MPEG2 W192 H128 F30:1 Ip A1:1 C420jpeg\n")
            for pic in pics:
                f.write(b"FRAME\n" + pic)
    with wave.open("sound.wav", "wb") as f:
        f.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        f.writeframes(b"".join(rng.randint(-15000, 15000).to_bytes(2, "little", signed=True)
                               for _ in range(96000)))
    return clips


def run(command, codes=(0,)):
    env = dict(os.environ, FRAMEALIGN_FFMPEG=str(command[0].with_name("ffmpeg")))
    proc = subprocess.run(command, timeout=15, capture_output=True, text=True, env=env)
    assert proc.returncode in codes, (command, proc.returncode, proc.stderr[-1000:])
    return proc.stdout, proc.stderr


def cli(root, names, cap=None, spans=False, extra=()):
    args = [root / "framealign", "--phash", "mean64", "--sadd", "--relock", *extra]
    if cap is not None:
        args += ["--max-pairs", str(cap)]
    if spans:
        args += ["--gap-spans"]
    return run([*args, *names], (0, 2))


def ff(root, names, cap=None, spans=False, audio=False):
    args = [root / "ffmpeg", "-hide_banner", "-nostdin", "-i", names[0], "-i", names[1]]
    if audio:
        args += ["-i", "sound.wav", "-i", "sound.wav"]
    graph = "[0:v][1:v]" + ("[2:a][3:a]avalign" if audio else "framealign") + "=relock=1"
    if cap is not None:
        graph += f":max_pairs={cap}"
    if spans:
        graph += ":gap_spans=1"
    labels = ["[l]", "[r]"] + (["[a]", "[b]"] if audio else [])
    args += ["-filter_complex", graph + "".join(labels)]
    for label in labels:
        args += ["-map", label]
    out, log = run([*args, "-f", "framehash", "-"])
    pads = [[] for _ in labels]
    for line in out.splitlines():
        if not line.startswith("#"):
            pad, dts, pts, duration, size, digest = map(str.strip, line.split(","))
            pads[int(pad)].append((int(dts), int(pts), int(duration), int(size), digest))
    pairs = [tuple(map(int, m)) for m in re.findall(
        r"pair=(\d+) reference=(\d+) candidate=(\d+) distance=(\d+) reference_pts=(\d+) candidate_pts=(\d+)", log)]
    gaps = [dict(position=p, left=[int(i), int(j)], right=[int(x), int(y)])
            for p, i, j, x, y in re.findall(
                r"gap_span position=(\w+) left=\[(\d+),(\d+)\) right=\[(\d+),(\d+)\)", log)]
    # Beta 8 called the same pre-dispatch selection "emitted". Accept old captures.
    limits = re.findall(r"pair_output limit=(\d+) available=(\d+) (?:planned|emitted)=(\d+) omitted=(\d+)", log)
    return pads, pairs, gaps, limits, re.findall(r"av_delta_us=[^\n]+", log)


def check(root, previous):
    media = generate()
    cases = {
        "lead": (60, "lead", [0, 0], [0, 2], [0, 1, 37, 60, 100000]),
        "gap": (55, "interior", [21, 26], [21, 21], [7, 37]),
        "tail": (53, "tail", [53, 60], [53, 53], [37]),
        "empty": (0, "unresolved", [0, 60], [0, 8], [37]),
    }
    total = audio_checks = 0
    for source, (available, position, l, r, limits) in cases.items():
        for reverse in (False, True):
            a, b = (source, "master") if reverse else ("master", source)
            names = [a + ".y4m", b + ".y4m"]
            gap = dict(position=position, left=r if reverse else l, right=l if reverse else r)
            base = cli(root, names)[0]
            report = json.loads(base)
            full = ff(root, names)
            assert report["matched_count"] == len(report["pairs"]) == available
            assert not full[2] and not full[3] and "pair_output" not in report
            if previous:
                assert cli(previous, names)[0] == base
                assert ff(previous, names) == full
            for cap in limits:
                emitted = min(cap or available, available)
                output = json.loads(cli(root, names, cap, True)[0])
                assert output.pop("gap_spans") == [gap]
                assert output["matched_count"] == emitted
                expected = dict(limit=cap, available=available, emitted=emitted, omitted=available-emitted)
                assert output.pop("pair_output", None) == (expected if cap else None)
                assert output["pairs"] == report["pairs"][:emitted]
                assert output["matched_steps"] == report["matched_steps"][:emitted]
                assert output["sadd"]["pairs"] == report["sadd"]["pairs"][:emitted]
                output["matched_count"] = available
                for key in ("pairs", "matched_steps"):
                    output[key] = report[key]
                output["sadd"]["pairs"] = report["sadd"]["pairs"]
                assert output == report
                pads, rows, gaps, counts, _ = ff(root, names, cap, True)
                assert gaps == [gap]
                assert counts == ([tuple(map(str, expected.values()))] if cap else [])
                assert pads == [pad[:emitted] for pad in full[0]]
                assert rows == full[1][:emitted] and len(rows) == emitted
                assert len(pads[0]) == len(pads[1]) == emitted
                for k, (index, i, j, distance, pts_a, pts_b) in enumerate(rows):
                    assert index == k and [i, j, distance] == report["pairs"][k]
                    assert (i, j) == (pts_a, pts_b)
                    for pad, pic in zip(pads, [media[a][i], media[b][j]]):
                        assert pad[k] == (k, k, 1, len(pic), hashlib.sha256(pic).hexdigest())
                total += 1
            if source == "lead":
                original = ff(root, names, audio=True)
                capped = ff(root, names, 37, True, audio=True)
                assert capped[0][:2] == [p[:37] for p in original[0][:2]]
                assert capped[1] == original[1][:37] and capped[2] == [gap]
                assert capped[0][2:] == original[0][2:]
                assert all(sum(row[2] for row in pad) == 96000 for pad in capped[0][2:])
                assert capped[4] == original[4] and len(capped[4]) == 1
                audio_checks += 1
    same = ["master.y4m"] * 2
    assert cli(root, same)[0] == cli(root, same, 0)[0]
    assert ff(root, same) == ff(root, same, 0)
    short = json.loads(cli(root, same, 7, True, ["--frames", "15"])[0])
    assert short["left_count"] == short["right_count"] == short["pair_output"]["available"] == 15
    assert short["matched_count"] == 7 and short["gap_spans"] == []
    for bad in ("-1", "100001"):
        status = subprocess.run([root / "ffmpeg", "-nostdin", "-hide_banner",
                                 "-i", same[0], "-i", same[1], "-filter_complex",
                                 f"[0:v][1:v]framealign=max_pairs={bad}[a][b]",
                                 "-map", "[a]", "-map", "[b]", "-f", "null", "-"],
                                timeout=15, text=True, capture_output=True)
        assert status.returncode != 0 and "max_pairs" in status.stderr
    _, log = cli(root, same, 37, True, ["-o", "result.json"])
    assert "60 pairs | 37 emitted | 23 omitted" in log
    assert len(json.loads(Path("result.json").read_text())["pairs"]) == 37
    print(json.dumps(dict(output_cases=total, av_cases=audio_checks, default_comparisons=8 if previous else 0,
                          input_limit=True, zero_unlimited=True, saved_report=True, invalid_limits=2)))


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (2, 3):
        raise SystemExit("Run python3 verify_pair_output.py PAIR_DIRECTORY [BETA7_PAIR_DIRECTORY]")
    candidate = Path(sys.argv[1]).resolve()
    old = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else None
    with TemporaryDirectory() as temp:
        before = Path.cwd()
        try:
            os.chdir(temp)
            check(candidate, old)
        finally:
            os.chdir(before)
