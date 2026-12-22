# SPDX-License-Identifier: LGPL-2.1-or-later
"""Recheck the signed offsets, pair identities and controls without media."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PINS = {
    'stats.json': '8ed0f3ca78390f44fcc2c339aa54139934dbf4a025bf117e9094ad03cf67341a',
    'aac.json': '9a0d591f6c75def807b0490c6d32e27833b219c1af4c0027f9736af80b07720b',
    'baseline.json': '0e250d85ba5bd4e98adc2492215fe69f73d04587bd62a283b17b0f3a0e323b8e',
    'timing.json': '2f3d228edde13cca2837f4c3951f70dae6e1f7971fd702ea7f7ba7d371bc2cab',
}
LABELS = {
    'matched': 'Matching PCM', 'aac': '96 kb/s AAC', 'silence': 'Silence',
    'replacement': 'Independent noise', 'one_tick_early': 'Sound early by 1 tick',
    'one_tick_late': 'Sound late by 1 tick', 'audio_cut': '100 ms sound deletion',
    'drift': '500 ppm clock stretch', 'different_video': 'Other video, same sound'
}


def read(path):
    raw = path.read_bytes()
    if path.name in PINS:
        assert sha256(raw).hexdigest() == PINS[path.name], path.name
    return json.loads(raw)


def load(folder, original=False):
    if original:
        av = read(folder/'stats.json')
        av['aac'] = read(folder/'aac.json')
        guards, timing = read(HERE/'baseline.json'), read(HERE/'timing.json')
    else:
        av, guards, timing = (read(folder/f'b4-{k}.json') for k in ('av', 'guard', 'timing'))
    builds = av['executables_sha256']
    assert builds.keys() == {'framealign', 'ffmpeg'}
    assert all(re.fullmatch('[a-f0-9]{64}', digest) for digest in builds.values())
    assert builds == guards['executables_sha256'] == {k: timing[k] for k in builds}, 'Mixed builds'
    assert timing['order'] == ['reference_first', 'delivery_first']
    assert guards['cases'].keys() == timing['offsets'].keys() == LABELS.keys()
    return av['cases'] + [av['aac']], guards['cases'], timing['offsets']


def pairs(row, mode):
    return set(map(tuple, row['arms'][mode]['pairs']))


def validate(old, new, trim, foreign=False):
    truth = set() if foreign else {(i, j) for j, i in enumerate(range(trim, 90, 2))}
    assert new['eligible'] == old['eligible'] == len(truth)
    assert new['pictures_sha256'] == old['pictures_sha256'], 'Changed decoded pictures'
    modes = {'picture', 'audio'} if trim else {'picture', 'audio', 'clock'}
    assert old['arms'].keys() == new['arms'].keys() == modes
    for row in (old, new):
        for mode in modes:
            arm, coords = row['arms'][mode], pairs(row, mode)
            assert coords <= truth, ('Wrong coordinate', coords - truth)
            assert list(map(tuple, arm['pairs'])) == sorted(coords), 'Duplicate or unordered pair'
            assert len(coords) == arm['correct'] and not arm['bad'] and arm['wrong'] == 0
            assert len(arm['anchors']) == 2 and arm['anchors'][0] == arm['checks']['audio_anchors']
            assert pairs(old, mode) <= coords, ('Lost coordinate', mode, pairs(old, mode) - coords)
        video, sound = pairs(row, 'picture'), pairs(row, 'audio')
        assert video <= sound, 'Audio displaced confirmed pictures'
        assert list(map(tuple, row['gained'])) == sorted(sound - video)
        assert not row['lost'] and not row['new_wrong']
        if not trim:
            assert pairs(row, 'clock') == sound and row['clock_diff'] == []


def verify(before, after):
    old, controls, earlier = before
    cases, guards, timing = after
    assert len(cases) == len(old) == 9 and timing == earlier
    for prior, case in zip(old, cases, strict=True):
        assert all(case[k] == prior[k] for k in ('scene', 'trim_ticks', 'sound'))
        trim, sound = case['trim_ticks'], case['sound']
        validate(prior, case, trim)
        if sound in ('silence', 'wrong_offset'):
            assert not case['gained']
        if trim == 12 and sound in ('matched', 'silence'):
            assert all(case[k] == v for k, v in guards[sound].items())
    matched = guards['matched']
    for name, row in guards.items():
        foreign = name == 'different_video'
        validate(controls[name], row, 12, foreign)
        if not foreign:
            assert row['pictures_sha256'] == matched['pictures_sha256']
            assert pairs(row, 'picture') == pairs(matched, 'picture')
        if name in ('silence', 'replacement', 'one_tick_early', 'one_tick_late'):
            assert not row['gained'], ('Unexpected assisted matches', name)
        if name in ('matched', 'different_video'):
            assert min(row['arms']['audio']['anchors']) > 0
        if name == 'aac':
            assert pairs(row, 'audio') == pairs(matched, 'audio')
        for sign, observed in zip((1, -1), timing[name], strict=True):
            if name not in ('matched', 'different_video', 'one_tick_early', 'one_tick_late'):
                assert observed is None
                continue
            ticks = 12 + {'one_tick_early': 1, 'one_tick_late': -1}.get(name, 0)
            lag = -sign * ticks * 1600
            delay = round(lag * 1_000_000 / 48000)
            assert observed == dict(lag_samples=lag, delay_us=delay, correlation=1.0,
                                    overlap_samples=(90 - max(12, ticks)) * 1600,
                                    av_delta_us=None if foreign else delay+sign*400000)


def millis(us):
    return 'Unknown' if us is None else f'{us/1000:g} ms'


def report(before, after):
    cases, controls, timing = after
    old = before[1]['matched']
    matched = controls['matched']
    a, b = len(pairs(old, 'audio')), len(pairs(matched, 'audio'))
    lines = [
        '# Beta 4 research · Sound after a 400 ms cut', '',
        f'Matching sound helped the native candidate recover **{b} of 39 pairs ({b/39:.2%})** '
        f'on a generated Beacon clip. [Beta 3](README.md) found {a} with sound. The {b-a} '
        f'additional pairs survived AAC encoding. {39-b} remain unanswered. No previously '
        'correct pair was lost in its own mode and no incorrect pair was accepted in these tests.', '',
        'The reference lasts three seconds at 30 fps. The delivery omits 12 pictures, keeps '
        'every other picture and resets timestamps to zero. Delivery picture j corresponds '
        'to reference picture 12 + 2 × j. All rows reuse that edit. The last row substitutes '
        'unrelated Traffic pictures with the same soundtrack and has no eligible pairs.', '',
        '| Delivery | Pictures only | With sound | Sound delay | A/V difference |',
        '|---|---:|---:|---:|---:|']
    for name, title in LABELS.items():
        row = controls[name]
        obs = timing[name][0] or {}
        lines.append(f"| {title} | {len(pairs(row, 'picture'))} | {len(pairs(row, 'audio'))} | "
                     f"{millis(obs.get('delay_us'))} | {millis(obs.get('av_delta_us'))} |")
    lines += [
        '', 'Sound delay is delivery time minus reference time. Reversing inputs negates each known '
        'offset. One tick is 1/30 second. A/V difference subtracts the video delay from the sound '
        'delay. The unrelated pictures have no A/V comparison even though the sound aligns. '
        'AAC fingerprints guided picture matching while the constant sound offset remained unknown.', '',
        'The sound is generated broadband noise. The audio deletion starts at 1.2 seconds and '
        'uses independent tail padding. The stretch accumulates about 1.3 ms in 2.6 seconds. '
        'Withholding a constant offset does not establish a drift estimate. The nine original '
        'comparisons and these nine control rows overlap. Do not sum gains across rows or add '
        'them to the [fixed 386 comparisons](../beta3/FIELDS.md).', '',
        '## Verify and replay', '',
        'Run from this directory using Python 3.11 or later. The offline check compares '
        '[original cases](stats.json), [AAC](aac.json), [400 ms controls](baseline.json) and '
        '[timing](timing.json) with the [candidate cases](b4-av.json), [controls](b4-guard.json) '
        'and [timing](b4-timing.json). It checks coordinate identities and offsets. The media '
        'replay additionally checks both input orders, Rust and FFmpeg parity and output samples.', '',
        '```sh', 'python3 -IB verify_av.py', '```', '',
        'For a fresh replay, follow the [fixture prerequisites](README.md#reproduce) and build '
        'the [matching candidate](../beta4/RESULTS.md). Set CLI and FF to its executables and '
        'OUT to a fresh directory. Keep the same encoder versions for identical decoded bytes.', '',
        '```sh', 'set -e', 'mkdir -p "$OUT"',
        'python3 -B measure.py "$CLI" "$FF" > "$OUT/b4-av.json"',
        'python3 -B audio_guards.py "$CLI" "$FF" --baseline baseline.json > "$OUT/b4-guard.json"',
        'python3 -B audio_timing.py "$CLI" "$FF" > "$OUT/b4-timing.json"',
        'python3 -IB verify_av.py --replay "$OUT"', '```', '']
    return chr(10).join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--original', type=Path, default=HERE, help='Directory containing stats.json and aac.json')
    p.add_argument('--replay', type=Path, help='Directory containing all three fresh b4-*.json files')
    p.add_argument('--report', type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error('Enable assertions')
    before, after = load(args.original, original=True), load(HERE)
    verify(before, after)
    if args.replay:
        replay = load(args.replay)
        verify(before, replay)
        assert replay == after, 'Replay differs from saved candidate'
    if args.report:
        args.report.write_text(report(before, after), encoding='utf-8')
    print('Verified prior coordinates, 400 ms controls, decoded picture hashes and signed offsets.')


if __name__ == '__main__':
    main()
