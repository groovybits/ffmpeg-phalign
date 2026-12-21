# SPDX-License-Identifier: LGPL-2.1-or-later
"""Follow-up on the frozen compressed sources. The file policy was developed separately."""
import argparse
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from beta_eval import beta_cases, encode, score


def run(args):
    from test_file_recovery import compare
    totals = {m: Counter() for m in ('local', 'eager', 'file')}
    states = Counter()
    print(beta_cases.verify())
    for spec, video, audio in beta_cases.cases():
        with TemporaryDirectory() as tmp:
            paths = [encode(Path(tmp), *v) for v in
                     zip('ab', video, audio, spec['crf'], spec['fps'], strict=True)]
            result = {}
            for mode in totals:
                pairs, state = compare(args.cli, args.ff, *paths, mode)
                rev, other = compare(args.cli, args.ff, *paths[::-1], mode)
                assert pairs == {(j, i, d) for i, j, d in rev} and state == other
                result[mode] = {(i, j) for i, j, _ in pairs}
                totals[mode].update(score(spec, result[mode]))
            states[state] += 1
            gold = beta_cases.eligible(spec)
            gain = result['file'] - result['local']
            print(spec['scene'], spec['case'], state, 'eligible additions', len(gain & gold), flush=True)
            assert result['local'] <= result['file']
            assert not gain - gold
            assert result['eager'] & gold <= result['file']
    print(totals, states)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('research_filter', 'cli', 'ff'):
        parser.add_argument(key, type=lambda s: Path(s).resolve(strict=True))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.research_filter))
    run(args)
