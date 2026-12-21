# SPDX-License-Identifier: LGPL-2.1-or-later
"""Evaluate the locked two-candidate picture and audio experiment. No scoring changes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import beta_cases
from dual_hints import reverse, solve


def score(spec, pairs):
    ids = spec['video_ids']
    gold = beta_cases.eligible(spec)
    changed = {(i, j) for i, j in pairs if j in spec['altered']}
    wrong = {(i, j) for i, j in pairs - changed if i != ids[j]}
    correct = gold & pairs
    ambiguous = pairs - correct - changed - wrong
    assert len(pairs) == sum(map(len, (correct, changed, wrong, ambiguous)))
    return dict(eligible=len(gold), correct=len(correct), missed=len(gold - pairs),
                altered=len(changed), wrong_time=len(wrong), ambiguous=len(ambiguous))


def recovery(spec, arms):
    """On the edited timeline, stop at the next authored cut, including audio cuts."""
    stride = 30//spec['fps'][1]
    stops = [tick for tick, _ in spec['cuts']] + [len(spec['video_ids'])*stride]
    events = []
    for (start, kind), stop in zip(spec['cuts'], stops[1:], strict=True):
        pool = {(i, j) for i, j in beta_cases.eligible(spec) if start <= j*stride < stop}
        first = {key: min((j*stride-start for i, j in pool & pairs), default=None)
                 for key, pairs in arms.items()}
        events.append(dict(at=start, until=stop, kind=kind, eligible=len(pool),
                           delay_ticks=first))
    return events


def encode(root, name, video, audio, crf, fps):
    from test_audioalign import run, wav
    path = root/(name+'.mkv')
    pcm = wav(root/(name+'.wav'), audio.ravel())
    run(['ffmpeg', '-v', 'error', '-n', '-f', 'rawvideo', '-s', '256x144',
         '-pix_fmt', 'yuv420p', '-r', str(fps), '-i', '-', '-i', pcm,
         '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-threads', '1',
         '-preset', 'veryfast', '-crf', str(crf), '-c:a', 'pcm_s16le', path],
        video.tobytes())
    check = run(['ffmpeg', '-v', 'error', '-nostdin', '-i', path,
                 '-map', '0:a:0', '-f', 's16le', '-'])
    assert check.stdout == audio.tobytes()
    return path


def measure(args, paths, raw, fps, dest):
    from test_audioalign import FLAGS, run
    from test_gap_trace import check_filter
    flags = [*FLAGS, '--guard-replays', '--guard-chroma', '--scenes', '--trace-gaps']
    report = json.loads(run([args.cli, *flags, *paths], allowed=(0, 2)).stdout)
    pts = [report[key+'_timing']['pts_us'] for key in ('left', 'right')]
    assert pts == [[round(i*1000/rate)*1000 for i in range(len(frames))]
                   for rate, frames in zip(fps, raw, strict=True)]
    check_filter(args.ff, paths, report, raw, dest, True)
    audio = json.loads(run([args.cli, '--audio-fingerprints', *paths]).stdout)
    assert audio['scored'] is False
    fixed = {(i, j) for i, j, _ in report['pairs']}
    hints = {(i, j) for i, j, *_ in report['gap_hints']['rows']}
    rows, slots = solve(raw, pts, fixed, hints, audio['anchors_us'])
    arms = dict(released=fixed, picture=fixed | rows['edges'], assisted=fixed | rows['sound'])
    return arms, slots, len(audio['anchors_us'])


def compare(spec, arms):
    gold = beta_cases.eligible(spec)
    video, sound = arms['picture'], arms['assisted']
    return dict(scores={key: score(spec, pairs) for key, pairs in arms.items()},
                gained=len((sound-video) & gold), lost=len((video-sound) & gold),
                cuts=recovery(spec, arms))


def trial(args, spec, video, audio):
    from test_replays import decode
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [encode(root, *inputs) for inputs in
                 zip('ab', video, audio, spec['crf'], spec['fps'], strict=True)]
        raw = [decode(path) for path in paths]
        assert list(map(len, raw)) == list(map(len, video))
        forward, slots, anchors = measure(args, paths, raw, spec['fps'], root/'fwd')
        back, bslots, banchors = measure(args, paths[::-1], raw[::-1], spec['fps'][::-1], root/'rev')
    # Both directions must be independently measured. Score on the authored axes.
    backward = {key: reverse(pairs) for key, pairs in back.items()}
    assert slots[:2] == bslots[:2]
    return dict(scene=spec['scene'], case=spec['case'], anchors=[anchors, banchors],
                primary_slots=slots[0], second_slots=slots[1],
                redirected=[slots[2], bslots[2]],
                order_differences={key: len(rows ^ backward[key]) for key, rows in forward.items()},
                forward=compare(spec, forward), reverse=compare(spec, backward))


def summary(rows):
    totals = {}
    for direction in ('forward', 'reverse'):
        scores = {}
        for arm in ('released', 'picture', 'assisted'):
            count = Counter()
            for row in rows:
                count.update(row[direction]['scores'][arm])
            scores[arm] = dict(count)
        totals[direction] = dict(scores=scores, gained=sum(r[direction]['gained'] for r in rows),
                                 lost=sum(r[direction]['lost'] for r in rows))
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('--smoke', action='store_true', help='Two cases only, no full benchmark')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    lock = beta_cases.verify()
    rows = []
    for spec, video, audio in beta_cases.cases():
        if args.smoke and (spec['scene'], spec['case']) not in {
                ('beacon', 'delayed_cut'), ('traffic', 'half_rate')}:
            continue
        rows.append(trial(args, spec, video, audio))
    print(json.dumps(dict(manifest_sha256=lock, smoke=args.smoke, ticks_per_second=30,
                          by_source={name: summary([r for r in rows if r['scene'] == name])
                                     for name in beta_cases.SOURCES},
                          overall=summary(rows), cases=rows), indent=2))


if __name__ == '__main__':
    main()
