# SPDX-License-Identifier: LGPL-2.1-or-later
"""Depth negotiation and common-light experiments, separate from benchmark v1 counts."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

import bench
import colour
import compare
import depth
import media as m
import score


def hdr(path, temp, tools):
    # Independent PQ transcode. Preserve the picture order and colour tags.
    n = 48
    reduced = temp/"half.mkv"
    m.ff("-i", path, "-map", "0:v:0", "-an", "-vf", "scale=iw/2:ih/2:flags=lanczos",
         "-threads", "1", "-frames:v", str(n), "-fps_mode", "passthrough",
         "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le",
         "-color_range", "tv", "-color_primaries", "bt2020", "-colorspace", "bt2020nc",
         "-color_trc", "smpte2084", "-x265-params",
         "log-level=error:crf=27:pools=none:frame-threads=1:keyint=30", reduced)
    raw_a, raw_b = (m.decode(p, n, True) for p in (path, reduced))
    light_a, info_a = colour.normalize(path, n)
    light_b, info_b = colour.normalize(reduced, n)
    m.ensure(all(info_a["source"][k] == 2*info_b["source"][k] for k in ("width", "height")),
             "Half-size transcode changed geometry")
    result = {"reference": info_a, "transcode": info_b, "tests": {}}
    # Same 3-frame cut and same oracle across all three approaches, including
    # the mixed-domain stress control. B has never been derived from proxy A.
    truth = [[i] for i in range(n) if not 21 <= i < 24]
    for label, a, b in (("pq_codes", raw_a, raw_b), ("mixed_domains", raw_a, light_b),
                        ("common_light", light_a, light_b)):
        paths = [temp/(label+s+".mkv") for s in ("A", "B")]
        raw = [a, [b[k] for k, in truth]]
        for frames, file in zip(raw, paths):
            m.encode(frames, m.CLOCK, file, "identity")
        data = {}
        for direction, step in (("forward", 1), ("reverse", -1)):
            maps = {}
            for key, (cli, ff) in tools.items():
                pairs = compare.run(cli, ff, key, paths[::step], raw[::step], temp)
                maps[key] = [p[::step] for p in pairs]
            data[direction] = score.paired(light_a, truth, maps, 21)
        result["tests"][label] = data
    return result


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--beta2", type=Path, nargs=2, required=True)
    p.add_argument("--regional", type=Path, nargs=2, required=True)
    p.add_argument("--track", choices=["core", "crowd"], default="core")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--floor-gib", type=int, default=16)
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    m.ensure(args.floor_gib >= 0 and not args.out.exists(), "Need a new output directory and valid floor")
    tools = {"beta2": args.beta2, "regional": args.regional}
    args.out.mkdir()
    for row in bench.SOURCES:
        if row["track"] != args.track or row["split"] == "reserve" or row["kind"] != "progressive":
            continue
        print(row["id"], flush=True)
        floor = args.floor_gib * 2**30
        with TemporaryDirectory(dir=args.out) as folder:
            temp = Path(folder)
            m.room(temp, floor)
            path = m.source(row, args.cache, temp, args.offline, floor)
            ref = m.decode(path, m.N, True)
            pair = [temp/"ref.mkv", temp/"main10.mkv"]
            m.encode(ref, m.CLOCK, pair[0], "identity")
            m.encode(ref, m.CLOCK, pair[1], "hevc10")
            result = {"id": row["id"], "split": row["split"], "track": row["track"]}
            result["depth"] = {k: depth.audit(cli, ff, k, pair, temp) for k, (cli, ff) in tools.items()}
            if row["track"] == "crowd":
                m.room(temp, floor)
                result["hdr"] = hdr(path, temp, tools)
            bench.put(args.out/(row["id"]+".json"), result)


if __name__ == "__main__":
    main()
