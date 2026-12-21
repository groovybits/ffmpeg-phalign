# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rebuild the repeat experiment and keep the decoded frames for local diagnostics."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zlib

from dual_hints import encode, measure_with_report, reverse
from repeat_check import competitors, gaps, historical, partition
from repeat_detail import follow
import repeat_inputs
import repeat_holdout
import repeat_detail_inputs
import repeat_followup

SIZE = 256*216
GROUPS = ('curve', 'diagonal', 'new', 'holdout', 'detail', 'followup', 'test', 'confirm', 'last', 'validation')


def cases(group):
    if group in ('curve', 'diagonal'):
        yield from historical(group)
    elif group == 'validation':
        from blend_validation import fresh
        yield from fresh()
    elif group == 'last':
        from blend_last import fresh
        yield from fresh()
    elif group == 'confirm':
        from blend_confirmation import fresh
        yield from fresh()
    elif group == 'test':
        from blend_inputs import fresh
        yield from fresh()
    else:
        module = dict(new=repeat_inputs, holdout=repeat_holdout, detail=repeat_detail_inputs,
                      followup=repeat_followup)[group]
        for row in module.fresh():
            if row[0] != 'omit_second':
                yield row


def predictions(args, paths, raw, root):
    f, slots, report = measure_with_report(args, paths, raw, root/'ab')
    r, swapped, back = measure_with_report(args, paths[::-1], raw[::-1], root/'ba')
    assert slots == swapped and gaps(report) == gaps(back)[::-1]
    for k in f.keys()-{'native'}:
        assert f[k] == reverse(r[k])
    found = [competitors(args.tool, lane) for lane in raw]
    sides = []
    for table, flags, images, seen in ((f, gaps(report), raw, found),
                                      (r, gaps(back), raw[::-1], found[::-1])):
        def split(method):
            return partition(table['rust'], table['sound'], flags, [v[method] for v in seen])
        timing = split('peak64')['timing']
        retained = split('motion96')['kept']
        restored = follow(args, images, timing, True)[0] if timing else set()
        assert restored <= timing and not restored & retained
        sides.append(retained | restored)
    extra = sides[0]
    assert extra == reverse(sides[1]) and extra <= f['sound'] and not extra & f['rust']
    return dict(extra=extra, rust=f['rust'], native=f['native'],
                native_reverse=reverse(r['native']), late=f['primary']-f['supported'],
                acoustic=f['sound']-f['edges'])


def trial(args, row, clean, output, index):
    from test_replays import decode
    label, q, left, right, path, x, y, edited, events, gop = row
    with TemporaryDirectory() as folder:
        d = Path(folder)
        paths = [encode(d, 'a', left, x, 20), encode(d, 'b', right, y, q, gop=gop)]
        raw = [decode(p) for p in paths]
        assert list(map(len, raw)) == [len(left), len(right)]
        rows = predictions(args, paths, raw, d)

    # The labels and clean encode enter only after predictions.
    a, b = list(map(bytes, left)), list(map(bytes, right))
    ca, cb = Counter(a), Counter(b)
    assert len(b) == len(path)
    assert all(i is None or j in edited or a[i] == b[j] for j, i in enumerate(path))
    gold = {(i, j) for j, i in enumerate(path) if i is not None and j not in edited
            and ca[a[i]] == cb[b[j]] == 1}
    if (args.group, label) in (('curve', 'joint'), ('test', 'clean'), ('confirm', 'clean'), ('last', 'clean'),
                              ('validation', 'clean')):
        assert not edited
        clean[q] = path, raw[1]
    equal, same_plane = set(), set()
    if edited and args.group in ('curve', 'test', 'confirm', 'last', 'validation'):
        assert clean[q][0] == path
        for j in edited:
            control = clean[q][1][j]
            if raw[1][j] == control:
                equal.add(j)
            plane = slice(256*144, None) if label == 'chroma_mark' else slice(0, 256*144)
            if raw[1][j][plane] == control[plane]:
                same_plane.add(j)

    def classify(i, j):
        if (i, j) in gold:
            return 'unique'
        if j in edited:
            return 'modified' if i == path[j] else 'shifted'
        if a[i] == b[j]:
            return 'ambiguous'
        return 'wrong'

    def summary(pairs):
        return dict(Counter(classify(i, j) for i, j in pairs))
    assert not (set(summary(rows['extra']))-{'unique', 'modified'})
    record = dict(group=args.group, case=label, crf=q, eligible=len(gold), sizes=list(map(len, raw)),
                  edited=len(edited), equal=sorted(equal), same_plane=sorted(same_plane),
                  counts={k: summary(v) for k, v in rows.items()},
                  pairs={k: [[i, j, classify(i, j)] for i, j in sorted(rows[k])]
                         for k in ('extra', 'rust')},
                  protected=sorted(rows['late'] & gold), sound=sorted(rows['acoustic'] & gold))
    for lane, frames in enumerate(raw):
        filename = output/f'{index}-{lane}.z'
        with filename.open('xb') as out:
            out.write(zlib.compress(b''.join(frames), 1))
    return record


def read(output):
    for index, line in enumerate((output/'rows.jsonl').read_text().splitlines()):
        row = json.loads(line)
        raw = [zlib.decompress((output/f'{index}-{lane}.z').read_bytes()) for lane in range(2)]
        assert list(map(len, raw)) == [n*SIZE for n in row['sizes']]
        yield row, raw


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff', 'tool', 'patch', 'out'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('group', choices=GROUPS)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    output = args.out/args.group
    output.mkdir()
    clean = {}
    with (output/'rows.jsonl').open('x') as handle:
        for index, row in enumerate(cases(args.group)):
            data = trial(args, row, clean, output, index)
            print(json.dumps(data, sort_keys=True), file=handle, flush=True)
