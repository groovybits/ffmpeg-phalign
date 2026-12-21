# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check group coverage and tabulate the pulse diagnostic JSON streams."""
import json
from pathlib import Path
import sys


SIZES = dict(controls=24, curved=22, vertical=20, phase=6, fresh=20)
RULES = ('direct', 'local', 'track', 'level', 'peak', 'both', 'combined')


def check_rules():
    """Pin exact thresholds, sign, plane, time direction and gap handling."""
    from chroma_hints import gates
    import numpy as np

    def flags(deltas, center, *, plane=0, path=None):
        if path is None:
            path = [(i, i) for i in range(len(deltas))]
        blank = np.full(256*144*3//2, 128, dtype=np.uint8)
        raw = [[blank.tobytes()]*(path[-1][0]+1), [blank.tobytes()]*(path[-1][1]+1)]
        for n, ((_, j), delta) in enumerate(zip(path, deltas, strict=True)):
            copy = blank.copy()
            uv = copy[256*144:].reshape(2, 72, 128)
            uv[plane if n == center else 0, 24:27, 32:35] = 128 + delta
            raw[1][j] = copy.tobytes()
        f = gates(raw, set(path), temporal=True)
        r = gates(raw[::-1], {(j, i) for i, j in path}, temporal=True)
        assert all(f[key] == {(j, i) for i, j in r[key]} for key in f)
        basic = gates(raw, set(path))
        assert basic == {k: f[k] for k in ('direct', 'local', 'track')}
        return {k for k in f if path[center] in f[k]}

    assert 'peak' not in flags([0, 23, 0], 1)
    assert 'peak' in flags([0, 24, 36], 1)
    assert 'peak' not in flags([0, 24, 37], 1)
    assert 'both' in flags([18, 14, 14], 1)
    assert 'both' not in flags([18, 14, 14], 0)
    assert 'both' not in flags([18, 14, 14], 2)
    assert 'both' not in flags([18, -14, 14], 1)
    assert 'both' not in flags([18, 14, 14], 1, plane=1)
    assert 'both' not in flags([18, 14, 14], 1, path=[(0, 0), (1, 4), (2, 5)])


def total(rows, *fields):
    def vector(row):
        for key in fields:
            row = row[key]
        return row
    return [sum(col) for col in zip(*(vector(r) for r in rows), strict=True)]


def summary(name, rows):
    eligible = sum(r['eligible'] for r in rows)
    changed = sum(r['modified'] for r in rows)
    print(name, 'cases', len(rows), 'eligible', eligible, 'modified', changed)
    for field in ('rust', 'native', 'native_reverse', 'sound'):
        counts = total(rows, field)
        right, wrong, edits, ambiguous, other_copy, other_edit = counts
        print(' ', field, counts, 'accepted' if field != 'sound' else 'proposed',
              right + wrong + edits + ambiguous, 'wrong index', wrong + other_copy + other_edit,
              'missed', eligible-right if field != 'sound' else 'n/a')
    for key in RULES:
        accepted = total(rows, key, 'remaining')
        flags = total(rows, key, 'rejected')
        fixed = total(rows, key, 'fixed_flagged')
        kept = total(rows, 'rust')[0] + accepted[0]
        lost = sum(r[key]['lost_protected'] for r in rows)
        print(' ', key, 'retained', accepted, 'flagged', flags, 'fixed flagged', fixed,
              'protected lost', lost, 'potential misses', eligible-kept,
              'known flagged', total(rows, 'known', key) if 'known' in rows[0] else '-')


def read(root, group):
    rows = [json.loads(line) for line in (root / (group + '.jsonl')).read_text().splitlines()]
    assert len(rows) == SIZES[group] == len({(r['case'], r['crf'], r['gop']) for r in rows})
    for r in rows:
        assert r['group'] == group
        if group in ('phase', 'fresh'):
            assert r['eligible'] + r['modified'] == 90
        assert r['rust'][0] + r['sound'][0] <= r['eligible']
        for key in RULES:
            arm = r[key]
            assert [x+y for x, y in zip(arm['remaining'], arm['rejected'], strict=True)] == r['sound']
            assert all(x <= y for x, y in zip(arm['fixed_flagged'], r['rust'], strict=True))
            assert arm['lost_protected'] <= min(arm['rejected'][0], r['protected'])
            if group in ('phase', 'fresh'):
                v = r['known'][key]
                assert v[0] <= r['eligible'] and v[2] <= r['modified']
                assert v[1] == v[3] == v[4] == v[5] == 0
    return rows


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit('Run with assertions enabled and the results directory as the sole argument')
    check_rules()
    data = {g: read(Path(sys.argv[1]), g) for g in SIZES}
    for name, group in data.items():
        summary(name, group)
    for gop in (None, 12, 1):
        summary('phase gop=' + str(gop), [r for r in data['phase'] if r['gop'] == gop])
    for crf in (28, 36):
        summary('fresh CRF ' + str(crf), [r for r in data['fresh'] if r['crf'] == crf])
    summary('fresh strong pulses', [r for r in data['fresh'] if r['case'].startswith('flash_')])
    for name in sorted({r['case'] for r in data['fresh']}):
        summary('fresh ' + name, [r for r in data['fresh'] if r['case'] == name])
