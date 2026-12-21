# SPDX-License-Identifier: LGPL-2.1-or-later
"""Offline routing experiment. No change to either executable or its scored output."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def should_retry(mode, seekable, live, sizes, pairs):
    """An unmatched span needs space for a fresh four-picture reciprocal run."""
    if mode not in ('off', 'auto'):
        raise ValueError('expected auto or off')
    if live or not seekable or mode == 'off':
        return False
    i = j = -1
    gap = False
    for a, b in [*sorted(pairs), sizes]:
        if a <= i or b <= j:
            raise ValueError('invalid map')
        gap |= min(a-i-1, b-j-1) >= 4
        i, j = a, b
    return gap


def controls():
    for live, seekable in ((True, True), (True, False), (False, False)):
        assert not should_retry('auto', seekable, live, (100, 100), set())
    assert not should_retry('off', True, False, (100, 100), set())
    assert not should_retry('auto', True, False, (10, 14), {(i, i+4) for i in range(10)})
    assert not should_retry('auto', True, False, (10, 10), {(3, 3), (6, 6)})
    assert should_retry('auto', True, False, (10, 10), {(0, 0), (5, 5)})
    assert should_retry('auto', True, False, (10, 10), {(5, 5)})


def fixtures():
    base = list(range(120))
    pad = list(range(120, 1320))
    yield 'intact', base, False
    yield 'trailing_only', base+pad, False
    yield 'late_start', pad+base, False
    yield 'middle', base[:40]+pad+base[40:], False
    yield 'middle_h264', base[:40]+pad+base[40:], True
    yield 'two_gaps', base[:28]+pad[:500]+base[28:77]+pad[500:]+base[77:], False
    yield 'four_left', base[:-4]+pad+base[-4:], False
    yield 'three_left', base[:-3]+pad+base[-3:], False
    yield 'different_program', pad[:120], False


def run(args):
    from test_bridge import clip, compare, video
    controls()
    media = list(clip(120, 9)) + list(clip(1200, 36))
    assert len(set(media)) == len(media)
    for name, ids, lossy in fixtures():
        assert len(set(ids)) == len(ids)
        truth = {(i, j) for j, i in enumerate(ids) if i < 120}
        with TemporaryDirectory() as temp:
            a, b = (Path(temp)/f'{side}.mkv' for side in ('ref', 'enc'))
            video(a, media[:120], '30')
            video(b, [media[i] for i in ids], '30', lossy)
            sizes = 120, len(ids)

            def search(enabled):
                def get(x, y):
                    return compare(args.ff, args.cli, x, y, enabled, True, True)[0]
                out = get(a, b)
                assert out == {(j, i) for i, j in get(b, a)}
                return out

            local = search(False)
            retry = should_retry('auto', True, False, sizes, local)
            assert retry == should_retry('auto', True, False, sizes[::-1],
                                         {(j, i) for i, j in local})
            assert not should_retry('auto', True, True, sizes, local)
            assert not should_retry('off', True, False, sizes, local)
            proposed = search(True) if retry else local
            lost = (local & truth) - proposed
            extra = proposed - truth
            print(name, 'retry', int(retry), 'eligible', len(truth),
                  'local', len(local & truth), 'proposed', len(proposed & truth),
                  'lost', len(lost), 'incorrect', len(extra), flush=True)
            assert not lost and not extra and not (local - truth)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    run(args)
