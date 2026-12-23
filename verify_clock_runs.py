#!/usr/bin/env python3
"""Generate independent field and clock controls for the optional reports."""
from fractions import Fraction
from itertools import groupby
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from verify_pair_output import cli, generate, run

RATES = [(24000, 1001), (24, 1), (25, 1), (30000, 1001),
         (30, 1), (50, 1), (60000, 1001), (60, 1)]


def write(name, pictures, num=25, den=1, order="p"):
    with open(name, "wb") as f:
        f.write(f"YUV4MPEG2 W192 H128 F{num}:{den} I{order} A1:1 C420jpeg\n".encode())
        for picture in pictures:
            f.write(b"FRAME\n" + picture)


def interleave(seq, order):
    for a, b in zip(seq[::2], seq[1::2]):
        if order == "b":
            a, b = b, a
        if order == "p":
            b = a
        # Alternate rows from different pictures. The source chroma is neutral.
        yield b"".join((a if i % 2 == 0 else b)[192*i:192*(i+1)]
                       for i in range(128)) + a[192*128:]


def make_vfr(pics):
    all_pictures = []
    for index, flag in enumerate("tbp"):
        frames = list(interleave(pics[index*16:(index+1)*16], flag))
        write(flag + ".y4m", frames, order=flag)
        all_pictures.extend(frames)
    # Separate fixture encoder and independent probe from PATH.
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", "t.y4m", "-i", "b.y4m",
                    "-i", "p.y4m", "-filter_complex",
                    "[0:v][1:v][2:v]concat=n=3:v=1:a=0,settb=1/1000,"
                    "setpts='if(lt(N,8),40*N,320+20*(N-8))'[v]",
                    "-map", "[v]", "-fps_mode", "passthrough", "-enc_time_base", "1:1000",
                    "-c:v", "ffv1", "-level", "3", "-threads", "1", "vary.mkv"],
                   timeout=20, check=True)
    return all_pictures, [40000 * min(8, i) + 20000 * max(i - 8, 0) for i in range(24)]


def probe(name, expected, order):
    result = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=time_base:frame=pts,interlaced_frame,top_field_first", "-of", "json", name],
        timeout=15))
    tick = Fraction(result["streams"][0]["time_base"]) * 1_000_000
    rows = result["frames"]
    assert [int(tick * f["pts"] + Fraction(1, 2)) for f in rows] == expected, name
    assert "".join("p" if not f["interlaced_frame"] else
                   "t" if f["top_field_first"] else "b" for f in rows) == order, name


def filter_run(root, names, enabled, audio):
    command = [root/"ffmpeg", "-nostdin", "-hide_banner", "-i", names[0], "-i", names[1]]
    graph = "[0:v][1:v]"
    if audio:
        command.extend(["-i", "sound.wav", "-i", "sound.wav"])
    graph += ("[2:a][3:a]avalign" if audio else "framealign")
    graph += "=relock=1:timeline_events=1:gap_spans=1:max_pairs=7"
    if enabled:
        graph += ":cadence_report=1"
    pads = ["[l]", "[r]"] + (["[a]", "[b]"] if audio else [])
    command.extend(["-filter_complex", graph + "".join(pads)])
    for pad in pads:
        command.extend(["-map", pad])
    raw, log = run([*command, "-f", "framehash", "-"])
    events = [json.loads(x) for x in re.findall(r"cadence_report=(\{.*?\})", log)]
    assert enabled or not events
    records = re.findall(r"(?:pair=|gap_span |timeline_event=|pair_output |av_delta_us=)[^\n]+", log)
    return events, (raw, records)


def expected_side(side, times, order, groups):
    rows = []
    start = 0
    for flag, g in groupby(order):
        end = start + len(list(g))
        label = {"p": "progressive", "b": "bottom_first", "t": "top_first"}[flag]
        rows.append(dict(kind="field_order", side=side, range=[start, end], order=label))
        start = end
    for start, end, rate in groups:
        diffs = [times[k+1]-times[k] for k in range(start, end)]
        rows.append(dict(kind="intervals", side=side, range=[start, end],
                         from_us=times[start], to_us=times[end],
                         min_us=min(diffs), max_us=max(diffs), compatible_fps=list(rate)))
    return rows


def conversion(root, pictures):
    # A deliberate 4:5 repeat pattern. Do not score an ambiguous repeat or
    # prescribe which occurrence the matcher must select.
    source = pictures[:48]
    write("film.y4m", source, 24)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", "film.y4m",
                    "-vf", "fps=30", "-f", "yuv4mpegpipe", "converted.y4m"],
                   timeout=15, check=True)
    with open("converted.y4m", "rb") as f:
        assert b"F30:1" in f.readline()
        delivered = []
        for _ in range(60):
            assert f.readline().startswith(b"FRAME")
            delivered.append(f.read(len(source[0])))
        assert not f.read()
    assert [p for p, _ in groupby(delivered)] == source
    repeats = [[i-1, i+1] for i in range(1, 60) if delivered[i] == delivered[i-1]]
    assert len(repeats) == 12
    for reverse in (False, True):
        names = ["film.y4m", "converted.y4m"][::(-1 if reverse else 1)]
        side = "left" if reverse else "right"
        full = json.loads(cli(root, names, 0, True, ["--timeline-events"])[0])
        baseline = json.loads(cli(root, names, 7, True, ["--timeline-events"])[0])
        report = json.loads(cli(root, names, 7, True, ["--timeline-events", "--cadence-report"])[0])
        rows = report.pop("cadence_report")
        assert report == baseline
        assert [r["range"] for r in report["timeline_events"]
                if r["kind"] == "same_thumbnail" and r["side"] == side] == repeats
        assert [r["compatible_fps"] for r in rows if r["kind"] == "intervals"] == (
            [[24, 1], [30, 1]][::(-1 if reverse else 1)])
        pairs = full["pairs"]
        expected = [dict(kind="pair_step", left=[a, i], right=[b, j])
                    for (a, b, _), (i, j, _) in zip(pairs, pairs[1:])
                    if i != a+1 or j != b+1]
        assert [r for r in rows if r["kind"] == "pair_step"] == expected
        logged, pads = filter_run(root, names, True, False)
        assert logged == rows
        assert pads == filter_run(root, names, False, False)[1]
    return len(repeats)


def check(root):
    media = generate()
    specs = {}
    cases = []
    def fixed(name, pictures, rate):
        num, den = rate
        n = len(pictures)
        write(name, pictures, num, den)
        times = [(i * den * 1000000 + num // 2) // num for i in range(n)]
        specs[name] = times, "p"*n, [(0, n-1, rate)]
    for rate in RATES:
        name = f"r{rate[0]}.y4m"
        fixed(name, media["master"], rate)
    for rate in RATES:
        # Vary the clock independently of the pictures.
        cases.append((f"r{rate[0]}.y4m", "r30.y4m"))
    fixed("gap.y4m", media["gap"], (30, 1))
    woven, times = make_vfr(media["master"])
    fixed("progressive.y4m", woven, (25, 1))
    specs["vary.mkv"] = times, "t"*8 + "b"*8 + "p"*8, [(0, 8, (25, 1)), (8, 23, (50, 1))]
    cases += [("vary.mkv", "progressive.y4m"), ("gap.y4m", "r30.y4m")]
    for name, (times, flags, _) in specs.items():
        probe(name, times, flags)
    runs = av = 0
    for first, second in cases:
        for reverse in ([False, True] if first != second else [False]):
            names = [first, second][::(-1 if reverse else 1)]
            expected = []
            for side, name in zip(("left", "right"), names):
                expected += expected_side(side, *specs[name])
            if "gap.y4m" in names:
                endpoints = [[20, 21], [20, 26]][::(-1 if reverse else 1)]
                expected.append(dict(kind="pair_step", left=endpoints[0], right=endpoints[1]))
            baseline = json.loads(cli(root, names, 7, True, ["--timeline-events"])[0])
            actual = json.loads(cli(root, names, 7, True,
                                    ["--timeline-events", "--cadence-report"])[0])
            events = actual.pop("cadence_report")
            assert actual == baseline and actual["matched_count"] == 7, names
            assert events == expected, (names, events, expected)
            for side, name in zip(("left", "right"), names):
                assert actual[side + "_timing"]["pts_us"] == specs[name][0]
            for audio in ([False, True] if first == "vary.mkv" else [False]):
                rows, delivered = filter_run(root, names, True, audio)
                assert rows == events, (names, rows, events)
                assert delivered == filter_run(root, names, False, audio)[1], names
                counts = [int(x.split(",")[0]) for x in delivered[0].splitlines() if not x.startswith("#")]
                assert counts.count(0) == counts.count(1) == 7
                if audio:
                    assert counts.count(2) and counts.count(3)
                    av += 1
            runs += 1
    repeats = conversion(root, media["master"])
    print(json.dumps(dict(rate_conversion_orders=2, repeated_ranges=repeats,
                          probed_sources=len(specs), probed_frames=sum(len(s[0]) for s in specs.values()),
                          fixed_rates=len(RATES), paired_reports=runs, av_reports=av,
                          field_transitions=[8, 16], variable_rate_transition=8,
                          cap=7, framehash_and_traces_unchanged=True)))


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Run python3 verify_clock_runs.py PAIR_DIRECTORY")
    pair = Path(sys.argv[1]).resolve()
    cwd = Path.cwd()
    with TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            check(pair)
        finally:
            os.chdir(cwd)
