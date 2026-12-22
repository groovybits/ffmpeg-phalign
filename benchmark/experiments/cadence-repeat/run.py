# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replay the two bounded file matchers against pre-encode picture identities."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import tempfile

import controls
import outputs


def clean(root, name, crf=16, src='testsrc2', rate='24', dest='30', gop=250, n=48):
    a, b = (root / f'{name}-{side}.mp4' for side in 'ab')
    controls._ff('-f', 'lavfi', '-i', f'{src}=size=640x360:rate={rate}',
                 '-frames:v', str(n), '-pix_fmt', 'yuv420p', '-an', '-c:v', 'libx264',
                 '-crf', '13', '-threads', '2', a)
    common = ['-threads', '1', '-i', a, '-an']
    fps = ['-vf', f'fps={dest}']

    def pixels(filters):
        md5 = controls._ff(*common, *filters, '-threads', '1', '-f', 'framemd5', '-')
        return [row.split(b',')[-1].strip() for row in md5.splitlines() if not row.startswith(b'#')]

    ids = {key: i for i, key in enumerate(pixels([]))}
    if len(ids) != n:
        raise RuntimeError(f'{name}: source pictures must be unique')
    truth = [ids[key] for key in pixels(fps)]
    if name == 'target' and truth != controls.CLEAN:
        raise RuntimeError('Unexpected repeat phase on the target input')
    controls._ff(*common, *fps, '-c:v', 'libx264', '-threads', '1', '-crf', str(crf),
                 '-g', str(gop), b)
    return name, a, b, truth


def fixtures(root):
    yield clean(root, 'target')
    yield clean(root, 'ntsc', rate='24000/1001', dest='30000/1001', gop=15)
    yield clean(root, 'short', n=8)
    yield clean(root, 'crf23', crf=23, gop=12)
    yield clean(root, 'crf32', crf=32, gop=60)
    yield clean(root, 'bars-motion', src='testsrc', gop=10)
    yield clean(root, 'double-rate', rate='48', dest='60')
    yield clean(root, 'other-ratio', rate='25', dest='30', n=50)
    yield from controls.cases(root)


def run(path, a, b, cadence, profile):
    flags = ['--phash', 'mean64', '--temporal', '--sadd', '--check-mixes',
             '--recover-overlays', '--texture', '--blend-guard', '--context',
             '--guard-chroma', '--guard-replays', '--trace-gaps']
    options = 'texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1:trace_gaps=1'
    for flag in ['relock' if profile == 'enhanced' else 'file-recovery',
                 'regional-recovery' if profile == 'regional' else None,
                 'cadence-recovery' if cadence else None]:
        if flag:
            flags.append('--' + flag)
            options += ':' + flag.replace('-', '_') + '=1'
    ff = path / 'ffmpeg'
    proc = subprocess.run(
        [path / 'framealign', *flags, a, b], env=dict(os.environ, FRAMEALIGN_FFMPEG=str(ff)),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=120)
    if proc.returncode not in (0, 2):
        proc.check_returncode()
    data = json.loads(proc.stdout)
    if proc.returncode != (0 if data['pairs'] else 2):
        raise RuntimeError("Inconsistent exit code")
    outputs.check(ff, a, b, options, data['pairs'])
    return data


def audit(name, a, b, truth, baseline, trial, profile):
    counts = Counter(truth)
    eligible = len(set(truth) - {None})
    unique = sum(x is not None and n == 1 for x, n in counts.items())
    report = dict(case=name, profile=profile, eligible=eligible, unique=unique, deliveries=len(truth))
    for key, x, y in [('forward', a, b), ('reverse', b, a)]:
        old = run(baseline, x, y, False, profile)
        new = run(trial, x, y, True, profile)
        if name == 'target' and run(trial, x, y, False, profile) != old:
            raise RuntimeError(f'{profile}: flag-off output changed')

        def rows(pairs):
            return [(i, j, d) if key == 'forward' else (j, i, d) for i, j, d in pairs]

        before, after = rows(old['pairs']), rows(new['pairs'])
        wrong = [(i, j) for i, j, _ in after if truth[j] != i]
        added = [p for p in after if p not in before]
        delta = [(i, j) for i, j, _ in added]
        if (set(before) - set(after) or set(wrong).intersection(delta)
                or any(counts[i] < 2 for i, _ in delta)
                or new['cadence_added'] != [list(p if key == 'forward' else p[::-1]) for p in delta]):
            raise RuntimeError(f'{name}/{key}: lost lock, false addition or inconsistent report')
        if name == 'target' and (len(before), len(after), wrong) != (36, 48, []):
            raise RuntimeError(f'Target regression on {key}')
        if name in ('short', 'other-ratio') and added:
            raise RuntimeError('Unsupported cadence promoted')
        report[key] = dict(before=len(before) - len(wrong), correct=len(after) - len(wrong),
                           unique_correct=sum(truth[j] == i and counts[i] == 1 for i, j, _ in after),
                           wrong=wrong, added=delta, missed=eligible - len(after) + len(wrong))
        if key == 'forward':
            forward = (before, after)
        else:
            report['transposed'] = forward == (before, after)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('baseline', 'trial', 'out'):
        parser.add_argument('--' + key, type=Path, required=True)
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory() as temp:
        for name, a, b, truth in fixtures(Path(temp)):
            for profile in (['file', 'enhanced', 'regional'] if name == 'target' else ['file']):
                row = audit(name, a, b, truth, args.baseline.resolve(), args.trial.resolve(), profile)
                results.append(row)
                f = row['forward']
                print(name, profile, f['before'], f['correct'], len(f['wrong']), row['transposed'], flush=True)
    args.out.write_text(json.dumps(results, separators=(',', ': '), indent=2) + '\n')


if __name__ == '__main__':
    main()
