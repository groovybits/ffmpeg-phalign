# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validate generated browser reports and publish only aggregate measurements."""
import hashlib
import json
from pathlib import Path
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def summarize(folder):
    def read(name):
        return json.loads((folder / (name + '.json')).read_text())

    seek = read('seek')
    identity = read('identity')
    digest = hashlib.sha256(Path(__file__).with_name('clock.mjs').read_bytes()).hexdigest()
    require(digest == seek['sha256'], 'wrong reader')
    native = identity['native']
    require(set(native) == {'forward', 'reverse'}, 'missing native run')
    for row in native.values():
        require(row['pairs'] == 47 and row['output_pictures'] == 94 and
                row['wrong'] == row['missing'] == 0, 'native edit')
    report = dict(reader=digest, ffmpeg=identity['ffmpeg'], wasm=identity['wasm'], native=native, engines=[])
    for short, engine in [('chrome', 'chromium'), ('firefox', 'firefox'), ('webkit', 'webkit')]:
        screen = read(short)
        edge = read('control' if short == 'chrome' else 'control-' + short)
        [pictures] = [r for r in identity['browsers'] if r['engine'] == engine]
        [interrupts] = [r for r in seek['browsers'] if r['name'] == engine]
        require(edge['engine'] == screen['engine'] == engine, 'wrong engine')
        require(len({r['version'] for r in (edge, screen, pictures, interrupts)}) == 1, 'version')
        rows = interrupts['all']
        modes = ['preroll', 'output', 'flush', 'error', 'index-wait', 'packet-wait', 'flush-wait']
        require([r['mode'] for r in rows] == [item for mode in modes for item in (mode, 'retry')], 'order')
        for r in rows:
            expected = {'error': 'project error', 'retry': 'success'}.get(r['mode'], 'cancelled')
            require(r['status'] == expected and r['afterAbort'] == r['late'] == r['active'] == 0
                    and r['created'] == r['closed'] and r['outputs'] == r['framesClosed'], 'cleanup')
            if r['mode'].endswith('-wait'):
                require(r['held'] and r['beforeRelease'], 'stalled')
            if r['mode'] == 'retry':
                require(r['projects'] == 90 and r['peak'] <= 24, 'retry')
        require([r['windows'][0]['count'] for r in pictures['clips'][:6]] ==
                [720, 720, 240, 60, 60, 60], 'timing')
        require(pictures['edit'] == dict(forward=47, reverse=47, wrong=0, missing=0), 'browser edit')
        require([r['exact'] for r in screen['cases']] == [240, 240, 228, 228, 0, 0] and
                all(r['wrong'] == r['missing'] == 0 for r in screen['cases']), 'phone kit')
        require([r['reverse'] for r in screen['full']] == [False, True] and
                all(r['correct'] == r['count'] == 1438 and
                    r['wrong'] == r['lost'] == r['missed'] == r['uncertain'] == 0
                    for r in screen['full']), 'full file')
        cases = edge['cases']
        require([r['name'] for r in cases] == ['left', 'right', 'quiet-left', 'quiet-right',
                'duplicate', 'hold', 'clock-step', 'unrelated-center'], 'edit challenge')
        for r, target in zip(cases, [16, 28, 16, 28, None, None, None, None]):
            a, b = r['outcomes']
            require(not a['reverse'] and b['reverse'] and a['added'] == b['added'] and
                    a['lost'] == b['lost'] == 0, 'direction')
            require([p[:2] for p in a['added']] == ([] if target is None else [[target, 16]]), 'endpoint')
        if 'endpoints' in report:
            require(report['endpoints'] == cases, 'endpoint distances')
        report['endpoints'] = cases
        retries = [r for r in rows if r['mode'] == 'retry']
        counts = [r['windows'][0]['count'] for r in pictures['clips']]
        report['engines'].append(dict(
            name=engine, version=edge['version'], successful_retries=len(retries),
            pictures_per_retry=retries[0]['projects'], closed_decoders=sum(r['closed'] for r in rows),
            closed_outputs=sum(r['framesClosed'] for r in rows),
            pending_interruptions=sum(bool(r.get('beforeRelease')) for r in rows),
            numbered=sum(counts[:3]), rotated=sum(counts[3:6]), edit=pictures['edit'],
            phone=screen['cases'], full_unique_both_orders=[r['correct'] for r in screen['full']]))
    return report


if __name__ == '__main__':
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
