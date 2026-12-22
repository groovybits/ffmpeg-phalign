# SPDX-License-Identifier: LGPL-2.1-or-later
"""Summarize both the target errors and all edited positions per setting."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify
import holdout


def summary(folder):
    totals = verify.audit(folder, list(verify.FILES))
    holdout.audit(folder/'holdout.jsonl')
    table = {key: Counter() for key in verify.GOP}
    for group in verify.ENCODES:
        for a, b in zip(verify.frozen(group), verify.read(folder/(group+'.jsonl')), strict=True):
            stats = table[b['profile']]
            targets = verify.TARGET.get(verify.label(b))
            errors = verify.coords(b['wrong'])
            stats.update(cases=1, errors=len(errors), old=len(a['wrong']),
                         correct=len(b['pairs'])-len(errors))
            if targets:
                stats['removed_'+str(targets[0])] += int(targets not in errors)
    for name, row in table.items():
        verify.check(row['cases']==10, 'Incomplete profile')
        print(name, dict(row))
    counts = Counter()
    for a,b in zip(verify.frozen('fresh'),verify.read(folder/'fresh.jsonl'),strict=True):
        counts[b['title']] += len(a['wrong'])-len(b['wrong'])
    verify.check(sum(counts.values())==totals['fresh']['rejected'], 'Ticker totals changed')
    print('Removed in GOP 10 and 20', dict(counts))


if __name__ == '__main__':
    summary(Path(sys.argv[1]) if len(sys.argv)>1 else HERE)
