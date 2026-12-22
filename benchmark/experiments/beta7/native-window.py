# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check both released interfaces on the same numbered high-rate phone kit."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cadence-repeat'))
from run import run  # noqa: E402


def require(value, message):
    if not value:
        raise ValueError(message)


def frames(path):
    out = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', path, '-an',
        '-fps_mode', 'passthrough', '-threads:v', '1', '-pix_fmt', '+yuv420p',
        '-f', 'framehash', '-hash', 'sha256', '-'], timeout=90)
    return [r.split(b',')[-1].strip() for r in out.splitlines() if not r.startswith(b'#')]


def clocks(path):
    out = subprocess.check_output([
        'ffprobe', '-v', 'error', '-threads', '1', '-select_streams', 'v:0',
        '-show_entries', 'frame=best_effort_timestamp_time', '-of', 'json', path], timeout=60)
    return [round(float(r['best_effort_timestamp_time'])*1_000_000) for r in json.loads(out)['frames']]


def excerpt(folder, source, times, hashes=None):
    # The CLI accepts whole files. Preserve the selected decoded YUV exactly
    # and verify original timestamps separately from the rebased input timeline.
    original = clocks(source)
    first = original.index(times[0])
    require(original[first:first+len(times)] == times, 'noncontiguous source map')
    dest = folder / source.with_suffix('.y4m').name
    subprocess.run([
        'ffmpeg', '-nostdin', '-v', 'error', '-n', '-threads', '1', '-i', source,
        '-an', '-vf', f'trim=start_frame={first}:end_frame={first+len(times)},setpts=PTS-STARTPTS',
        '-fps_mode', 'passthrough', '-threads:v', '1', '-pix_fmt', '+yuv420p', dest],
        check=True, timeout=60)
    require(frames(dest) == (hashes if hashes is not None else frames(source))[first:first+len(times)], 'excerpt changed pixels')
    require(clocks(dest) == [round(i*1_001_000/60) for i in range(len(times))], 'excerpt cadence')
    return dest


def markers(path):
    raw = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', path, '-an',
        '-vf', 'crop=264:28:0:0,scale=11:1:flags=area,format=gray', '-threads', '1',
        '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'], timeout=60)
    require(len(raw) % 11 == 0, 'invalid marker strip')
    return [sum((raw[i+k] > 128) << k for k in range(11)) for i in range(0, len(raw), 11)]


def walk(folder, media):
    a, b = media / 'A.mp4', media / 'B.mp4'
    x, y = markers(a), markers(b)
    ta, tb = clocks(a), clocks(b)
    require(x == list(range(1439)) and y == [0]*60 + x, 'incorrect marker strip')
    require(len(ta) == len(x) and len(tb) == len(y), 'missing timestamp')
    require([t+1_001_000 for t in ta] == tb[60:], 'clock offset')
    # Use the same source-coordinate windows and margins on both sides.
    # No reference to the visible numbers or known shift when selecting windows.
    span, guard = 768, 96
    hashes = [frames(a), frames(b)]
    merged = {'forward': [], 'reverse': []}
    windows = []
    for lo in range(0, min(len(ta), len(tb)), span-2*guard):
        hi = lo+span
        last = hi >= max(len(ta), len(tb))
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            first = excerpt(Path(tmp), a, ta[lo:hi], hashes[0])
            second = excerpt(Path(tmp), b, tb[lo:hi], hashes[1])
            check = {'start':lo, 'lengths':[len(ta[lo:hi]), len(tb[lo:hi])]}
            for direction, left, right in [('forward', first, second), ('reverse', second, first)]:
                pairs = run(folder, left, right, True, 'regional')['pairs']
                kept = [(lo+i,lo+j,d) for i,j,d in pairs if (not lo or i>=guard)
                        and (last or i<span-guard)]
                check[direction] = {'raw':len(pairs), 'owned':len(kept)}
                merged[direction].extend(kept)
            windows.append(check)
        if last:
            break
    maps = {'windows':windows}
    for direction, pairs in merged.items():
        canonical = [(i,j,d) if direction=='forward' else (j,i,d) for i,j,d in pairs]
        require(all(i<k and j<l for (i,j,_),(k,l,_) in zip(canonical,canonical[1:])),
                'duplicate or crossing at ownership boundary')
        exact = [(i, j, d) for i, j, d in canonical if x[i] and x[i] == y[j]]
        uncertain = sum(x[i] == y[j] == 0 for i, j, _ in canonical)
        require(all(tb[j]-ta[i] == 1_001_000 for i, j, _ in exact), 'wrong source timing')
        maps[direction] = dict(correct=len(exact), wrong=len(pairs)-len(exact)-uncertain,
                               missed=len(x)-1-len(exact), uncertain=uncertain,
                               max_distance=max((d for _,_,d in exact),default=None))
        if direction == 'forward':
            forward = canonical
        else:
            maps['same_pairs_and_distances'] = forward == canonical
    return maps


def verify(folder, generator, cli, ff, mode):
    require(sha256(generator.read_bytes()).hexdigest() ==
            'f9d855d9a6888f8bcdb0fcd63e4ca2ae3e5cebf3b7a9ea7885e10e8ccfb742be', 'wrong fixture generator')
    media = folder / 'source'
    subprocess.run(['sh', generator, media], check=True, stdout=subprocess.DEVNULL, timeout=150)
    (folder / 'framealign').symlink_to(cli)
    (folder / 'ffmpeg').symlink_to(ff)

    if mode == 'walk':
        return walk(folder, media)
    require(mode == 'windows', 'expected windows or walk')

    def expected(name):
        with (media / f'expected-{name}.csv').open() as src:
            reader = csv.reader(src)
            next(reader)
            return [tuple(map(int, row)) for row in reader]

    full = expected('B')
    a_times = [r[0] for r in full]
    require(len(full) == 240 and len(set(a_times)) == 240, 'reference coverage')
    a = excerpt(folder, media / 'A.mp4', a_times)
    checks = {}
    for name, count in [('B', 240), ('cut', 228), ('other', 0)]:
        target = expected(name) if count else []
        b_times = [r[1] for r in target] if count else clocks(media / 'other.mp4')
        b = excerpt(folder, media / (name+'.mp4'), b_times) if name == 'B' else media / (name+'.mp4')
        require(len(target) == count, 'target count')
        if name != 'B':
            require(clocks(b) == b_times, 'candidate coverage')
        require(len(b_times) == (count or 240), 'candidate length')
        distances = None
        results = {}
        for direction, left, right in [('forward', a, b), ('reverse', b, a)]:
            pairs = run(folder, left, right, True, 'regional')['pairs']
            canonical = [(i, j, d) if direction == 'forward' else (j, i, d) for i, j, d in pairs]
            observed = [(a_times[i], b_times[j], b_times[j]-a_times[i], full[i][3]) for i, j, _ in canonical]
            require(observed == target, f'{name} {direction} got {len(observed)} pairs, expected {count}')
            require(distances is None or distances == canonical, 'reversed distance changed')
            distances = canonical
            results[direction] = dict(exact=count, wrong=0, missed=0, output_pictures=2*count,
                                      max_distance=max((d for _, _, d in canonical), default=None))
        checks[name] = results
    return checks


if __name__ == '__main__':
    bench, cli, ff = map(lambda s: Path(s).resolve(strict=True), sys.argv[1:4])
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(verify(Path(temp), bench / 'tests/ui/phone-fixtures.sh', cli, ff, sys.argv[4]), indent=2))
