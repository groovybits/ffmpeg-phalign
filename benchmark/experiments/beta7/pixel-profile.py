# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check optional full-resolution and cadence passes on the disagreement."""
import json
from pathlib import Path
import runpy
import sys

if __name__ == '__main__':
    check = runpy.run_path(str(Path(__file__).with_name('first-native.py')))['check']
    build, a, b = (Path(v).resolve(strict=True) for v in sys.argv[1:])
    trials = {}
    for mode, cadence, profile in [
            ('file', False, 'file'),
            ('cadence', True, 'file'),
            ('regional', False, 'regional')]:
        forward, reverse = check(build, a, b, cadence, profile)
        if forward != reverse:
            raise ValueError('orientation disagreement')
        trials[mode] = forward
    print(json.dumps(trials))
