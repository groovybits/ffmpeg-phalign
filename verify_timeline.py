#!/usr/bin/env python3
"""Opt-in observation checks. Use only the public output fixtures."""
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from verify_pair_output import cli, generate, run


def filtered(root, names, enabled, audio, cap, jump=False):
    args = [root / "ffmpeg", "-hide_banner", "-nostdin", "-i", names[0], "-i", names[1]]
    graph = ""
    if jump:
        graph += "[0:v]setpts='PTS+if(gte(N,20),4,0)'[x];[x]"
    else:
        graph += "[0:v]"
    graph += "[1:v]"
    if audio:
        args += ["-i", "sound.wav", "-i", "sound.wav"]
        graph += "[2:a][3:a]avalign"
    else:
        graph += "framealign"
    graph += f"=relock=1:gap_spans=1:max_pairs={cap}"
    if enabled:
        graph += ":timeline_events=1"
    pads = ["[l]", "[r]"] + (["[a]", "[b]"] if audio else [])
    args += ["-filter_complex", graph + "".join(pads)]
    for pad in pads:
        args += ["-map", pad]
    raw, log = run([*args, "-f", "framehash", "-"])
    data = [json.loads(v) for v in re.findall(r"timeline_event=(\{.*?\})", log)]
    assert enabled or not data
    trace = re.findall(r"(?:pair=|pair_output |gap_span |av_delta_us=)[^\n]+", log)
    return data, (raw, trace)


def check(root):
    media = generate()
    # Put existing flat frames inside a known interval, beyond the export cap.
    with open("review.y4m", "wb") as f:
        f.write(Path("master.y4m").read_bytes().split(b"\n", 1)[0] + b"\n")
        for frame in media["master"][:22] + media["empty"] + media["master"][30:]:
            f.write(b"FRAME\n" + frame)
    count = cli_count = 0
    for name in ("lead", "gap", "empty", "review"):
        for reverse in (False, True):
            names = ["master.y4m", name + ".y4m"][::(-1 if reverse else 1)]
            all_events = None
            for cap in (0, 7):
                cli_count += 1
                base = json.loads(cli(root, names, cap, True)[0])
                report = json.loads(cli(root, names, cap, True, ["--timeline-events"])[0])
                events = report.pop("timeline_events")
                assert report == base
                assert all_events is None or events == all_events
                all_events = events
                if name == "empty":
                    side = "left" if reverse else "right"
                    assert events == [dict(kind=k, side=side, range=[0, 8])
                                      for k in ("same_thumbnail", "quiet_run")], events
                elif name == "review":
                    side = "left" if reverse else "right"
                    expected = [dict(kind=k, side=side, range=[22, 30])
                                for k in ("same_thumbnail", "quiet_run")]
                    expected.append(dict(kind="both_unmatched", left=[22, 30], right=[22, 30]))
                    assert events == expected, events
                else:
                    assert events == [], events
                for audio in ([False, True] if name == "lead" else [False]):
                    actual, pads = filtered(root, names, True, audio, cap)
                    assert actual == events, (name, actual, events)
                    assert pads == filtered(root, names, False, audio, cap)[1]
                    count += 1
    names = ["master.y4m"] * 2
    events, pads = filtered(root, names, True, False, 7, True)
    assert pads == filtered(root, names, False, False, 7, True)[1]
    assert events == [dict(kind="long_step", side="left", at=20, before_us=633333,
                           after_us=800000, median_step_us=33333)], events
    print(json.dumps(dict(cli_cases=cli_count, filtered_cases=count, delayed_clock_cases=1,
                          default_reports_unchanged=True, framehash_and_trace_unchanged=True)))


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Run python3 verify_timeline.py PAIR_DIRECTORY")
    pair = Path(sys.argv[1]).resolve()
    initial = Path.cwd()
    with TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            check(pair)
        finally:
            os.chdir(initial)
