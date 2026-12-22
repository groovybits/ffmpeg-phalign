# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compare both interfaces at 50 and 59.94 pictures/s on later source windows."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replay import fields, bench, compare, m, ensure
from audit import checked_pairs

SAVED = HERE/'field-controls.jsonl'
TITLES = ('akiyo', 'crew', 'mobile', 'news', 'foreman', 'container')
MODES = ('wrong', 'bwdif', 'yadif', 'progressive', 'hold')


def cases():
    for name in TITLES:
        for parity in ('tff', 'bff'):
            for mode in MODES:
                yield name, parity, mode


def accept(tools, files, frames, root, clocks):
    traces = []
    check = compare._verify
    for step in (1, -1):
        def capture(log, report, outputs, raw):
            retained = check(log, report, outputs, raw)
            stamps = [report[side+'_timing']['pts_us'] for side in ('left', 'right')]
            ensure(stamps == [[1000*(t-c[0]) for t in c] for c in clocks[::step]], 'Clock drift')
            traces.append(dict(pairs=[list(pair[::step]) for pair in retained],
                               distances=[p[2] for p in report['pairs']],
                               outputs=[m.sha(path) for path in outputs[::step]],
                               steps=[list(p[:2][::step])+[p[2]] for p in report['matched_steps']]))
            return retained
        with patch.object(compare, '_verify', capture):
            compare.run(*tools, 'regional', files[::step], frames[::step], root)
    ensure(len(traces) == 2 and traces[0] == traces[1], 'Input order changed result')
    return traces[0]


def generate(args):
    root = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    builds = {tag: [(getattr(args, tag)/tool).resolve(strict=True) for tool in ('framealign', 'ffmpeg')]
              for tag in ('v50', 'fields2')}
    hashes = [list(map(m.sha, tools)) for tools in builds.values()]
    ensure(all(a != b for a, b in zip(*hashes)), 'Expected two different builds')
    current = None
    with args.out.open('x') as out:
        for title, parity, mode in cases():
            m.room(root, floor)
            if current != title:
                source = bench.BY_ID[title]
                ensure(source['split'] in ('development', 'evaluation'), 'Reserve input')
                path = m.source(source, args.cache, root, True, floor)
                pictures = m.decode(path, 270, True)[150:]
                ensure(len(set(pictures)) == 120, 'Reference window must be unique')
                current = title
            ref = pictures if mode != 'hold' else [pictures[i//2] for i in range(120)]
            with TemporaryDirectory(dir=root) as tmp:
                folder = Path(tmp)
                rate = fields.ref_rate('progressive', parity+'_bwdif')
                if mode in ('hold', 'progressive'):
                    delivered = ref
                else:
                    delivered, ids, clock, _ = fields.render(ref, path, 'progressive', folder,
                                                             parity+'_'+mode)
                    ensure(ids == [[i ^ int(mode == 'wrong')] for i in range(120)]
                           and clock == rate, 'Unexpected field ancestry')
                files = [folder/'a.mkv', folder/'b.mkv']
                pts = [m.encode(ref, rate, files[0], 'identity'),
                       m.encode(delivered, rate, files[1], 'avc')]
                raw = [m.decode(p, 120) for p in files]
                ensure(raw[0] == ref, 'Reference changed')
                row = dict(spec=[title, parity, mode], pts_ms=pts,
                           decoded=[sha256(b''.join(deck)).hexdigest() for deck in raw])
                for tag, tools in builds.items():
                    row[tag] = accept(tools, files, raw, folder, pts)
                print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
    ensure(hashes == [list(map(m.sha, tools)) for tools in builds.values()], 'Build changed')


def verify(rows):
    totals = {}
    refs = {}
    for row, spec in zip(rows, cases(), strict=True):
        title, parity, mode = spec
        ensure(tuple(row['spec']) == spec, 'Reordered control')
        key = (title, mode == 'hold')
        ensure(refs.setdefault(key, row['decoded'][0]) == row['decoded'][0], 'Changed reference')
        clock = [20*i if parity == "bff" else (1001*i+30)//60 for i in range(120)]
        ensure(row['pts_ms'] == [clock]*2, 'Wrong field clock')
        before, after = [checked_pairs(row, row[k]['pairs']) for k in ('v50','fields2')]
        if mode == 'hold':
            ensure(row['v50'] == row['fields2'], 'Repeated picture control changed')
            totals.setdefault(mode, Counter()).update(cases=1, emitted=len(after))
            continue
        truth = {(i ^ int(mode == 'wrong'), i) for i in range(120)}
        ensure(after <= before and not ((before-after) & truth), 'Added or lost a good pair')
        ensure(after <= truth, 'Wrong time on a control')
        if before == after:
            ensure(row['v50'] == row['fields2'], 'Retained output changed')
        total = totals.setdefault(mode, Counter())
        total.update(cases=1, correct=len(after & truth), wrong=len(after-truth),
                     removed_wrong=len(before-after), lost=len((before-after) & truth))
    return totals


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('v50','fields2','cache','out'):
        p.add_argument('--'+key, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.cache and args.v50 and args.fields2 and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    rows = [json.loads(line) for line in (args.out or SAVED).read_text().splitlines()]
    for name, counts in verify(rows).items():
        print(name, dict(counts))
    if args.out and SAVED.exists():
        ensure(rows == [json.loads(line) for line in SAVED.read_text().splitlines()], 'Control drift')
