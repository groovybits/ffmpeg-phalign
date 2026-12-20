"""Separate the effect of earlier pictures from that of altered decoded pixels.

Produce two x264 encodes of an 80-frame clip with identical final 11 source
frames. Cross the decoded prefixes and tails, losslessly, at the same PTS.
Check the Rust CLI and FFmpeg adapter on every combination in both orders.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import confirm_motion
import hidden_motion
import tail_scenes
from test_detail import render
from test_exposure import edit
from test_paired_zoom import encode
from test_sequence import matches

N, CUT = 80, 69
Y = 256 * 144
TAIL = set(range(CUT, N))


def cases():
    yield 'fixed', 'courtyard', hidden_motion.render('courtyard'), 15, 20
    yield 'fixed', 'weave', render('weave'), 15, 31
    yield 'fixed', 'sorter', confirm_motion.render('sorter'), 5, 39
    for scene in ('dials', 'slats'):
        straight = tail_scenes.scene(scene, False)
        turn = tail_scenes.scene(scene, True)
        assert np.array_equal(straight[:CUT], turn[:CUT])
        assert np.all(np.any(straight[CUT:] != turn[CUT:], axis=1))
        for name, source in [('straight', straight), ('turn', turn)]:
            for percent, crf in [(15, 31), (5, 39)]:
                yield 'new', scene + '-' + name, source, percent, crf


def decode(path):
    raw = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-nostdin', '-threads', '1', '-i', path,
        '-map', '0:v:0', '-threads', '1', '-fps_mode', 'passthrough',
        '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], timeout=60)
    return np.frombuffer(raw, np.uint8).reshape(N, Y*3//2)


def inspect(path):
    info = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=time_base,width,height,pix_fmt:frame=key_frame,pts',
        '-of', 'json', path], timeout=60))
    s, frames = info['streams'][0], info['frames']
    assert (s['width'], s['height'], s['pix_fmt'], s['time_base']) == (256, 144, 'yuv420p', '1/1000')
    assert [f['pts'] for f in frames] == [round(i*1000/30) for i in range(N)]
    return [i for i, f in enumerate(frames) if f['key_frame']]


def write(path, frames, crf, force):
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-n', '-filter_threads', '1',
           '-f', 'rawvideo', '-s', '256x144', '-pix_fmt', 'yuv420p', '-r', '30',
           '-i', '-', '-c:v', 'libx264', '-crf', str(crf), '-preset', 'veryfast', '-threads', '1']
    if force:
        cmd += ['-force_key_frames', 'expr:eq(n,69)']
    subprocess.run([*cmd, '-fps_mode', 'passthrough', path], input=frames.tobytes(),
                   check=True, timeout=60)
    keys = inspect(path)
    assert (CUT in keys) == force
    return keys


def score(pairs, truth, altered):
    valid = pairs & truth
    wrong = pairs - truth
    hits = {j for _, j in valid}
    assert all(i == j for i, j in valid)
    return dict(eligible=len(truth), correct=len(valid), missed=len(truth-valid),
                accepted=len(pairs), wrong=len(wrong),
                wrong_on_blends=sum(j in altered for _, j in wrong),
                tail_hits=sorted(hits & TAIL),
                tail_wrong=sorted((i, j) for i, j in wrong if j in TAIL),
                tail_absent=sorted(TAIL - {j for _, j in pairs}))


def compare(root, cli, ff, group, name, source, percent, crf, force):
    edited, altered = edit(source, percent)
    assert (source.shape, source.dtype) == ((N, Y*3//2), np.uint8)
    assert max(altered) == CUT-1 and np.array_equal(source[CUT:], edited[CUT:])
    raw = set(map(bytes, source))
    assert len(raw) == N and all(bytes(edited[i]) not in raw for i in altered)
    ref = root/'reference.mkv'
    encode(ref, source)
    inspect(ref)
    assert np.array_equal(decode(ref), source)
    streams, keys, decoded, original = {}, {}, {}, {}
    for k, clip in [('C', source), ('M', edited)]:
        path = root/(k+'.mkv')
        keys[k] = write(path, clip, crf, force)
        decoded[k] = decode(path)
        original[k] = matches(cli, ff, ref, path, N, N)
    # For each crossing, all content from position 69 onward was clean
    # BEFORE encoding. Only the chosen prefix determines the edit labels.
    for p in 'CM':
        truth = {(i, i) for i in range(N) if p == 'C' or i not in altered}
        for q in 'CM':
            candidate = np.concatenate([decoded[p][:CUT], decoded[q][CUT:]])
            path = root/(p+q+'.mkv')
            encode(path, candidate)
            inspect(path)
            assert np.array_equal(decode(path), candidate)
            found = matches(cli, ff, ref, path, N, N)
            if p == q:
                assert found == original[p], 'Lossless re-encode changed the pair map'
            record = score(found, truth, altered if p == 'M' else set())
            assert len(record['tail_hits']) + len(record['tail_wrong']) + len(record['tail_absent']) == N-CUT
            streams[p+q] = record
    diff = decoded['C'] != decoded['M']
    changes = {}
    for plane, sample in [('Y', diff[:, :Y]), ('Cb', diff[:, Y:Y+Y//4]), ('Cr', diff[:, Y+Y//4:]), ('any', diff)]:
        change = sample.any(axis=1)
        changes[plane] = [int(change[:CUT].sum()), int(change[CUT:].sum())]
    hits = {v:set(row['tail_hits']) for v, row in streams.items()}
    # The two contrasts are measured with the other factor held fixed.
    prefix = [(hits['C'+q] ^ hits['M'+q]) for q in 'CM']
    tail = [(hits[p+'C'] ^ hits[p+'M']) for p in 'CM']
    if not changes['any'][1]:
        assert not any(tail) and streams['CC'] == streams['CM'] and streams['MC'] == streams['MM']
    return dict(group=group, scene=name, percent=percent, crf=crf, force=force,
                keys=keys, different=changes, streams=streams,
                prefix_changes=sorted(set.union(*prefix)), tail_changes=sorted(set.union(*tail)),
                both=sorted(set.union(*prefix) & set.union(*tail)),
                lost=sorted(hits['CC']-hits['MM']), gained=sorted(hits['MM']-hits['CC']))


def summary(rows):
    totals = dict(cases=len(rows), tail_positions=len(rows)*(N-CUT),
                  decoded_different=sum(r['different']['any'][1] for r in rows))
    for field in ('prefix_changes', 'tail_changes', 'both', 'lost', 'gained'):
        totals[field] = sum(len(r[field]) for r in rows)
    for key in ('CC', 'MM'):
        total = Counter()
        for row in rows:
            result = row['streams'][key]
            total.update({k:v for k, v in result.items() if isinstance(v, int)})
            total.update({k:len(v) for k, v in result.items() if isinstance(v, list)})
        totals[key] = dict(total)
    return totals


def main():
    if not __debug__:
        raise SystemExit('Assertions must be enabled')
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('cli', 'ffmpeg', 'output'):
        p.add_argument(key, type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error('Choose a new output file')
    cli, ff = args.cli.resolve(strict=True), args.ffmpeg.resolve(strict=True)
    rows = []
    for params in cases():
        for force in (False, True):
            with TemporaryDirectory() as tmp:
                row = compare(Path(tmp), cli, ff, *params, force)
            rows.append(row)
            print(params[1], params[-1], force, row['different']['any'][1],
                  row['prefix_changes'], row['tail_changes'], flush=True)
    assert len(rows) == 22
    groups = {g: {kind:summary([r for r in rows if r['group'] == g and r['force'] == force])
                  for kind, force in [('ordinary', False), ('forced', True)]}
              for g in ('fixed', 'new')}
    encoder = subprocess.check_output(['ffmpeg', '-version'], text=True).split()[2]
    hashes = {k:sha256(f.read_bytes()).hexdigest() for k, f in [('cli', cli), ('filter', ff)]}
    with args.output.open('x') as out:
        json.dump(dict(ffmpeg=encoder, numpy=np.__version__, sha256=hashes, totals=groups, rows=rows),
                  out, indent=2)
        out.write('\n')


if __name__ == '__main__':
    main()
