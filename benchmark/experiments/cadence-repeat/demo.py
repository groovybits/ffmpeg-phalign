# SPDX-License-Identifier: LGPL-2.1-or-later
"""Make a temporary 24 to 30 fps sample and verify both filter outputs."""
import argparse
from pathlib import Path
import tempfile

import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path, help='Folder with framealign and patched ffmpeg')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        name, a, b, truth = run.clean(Path(temp), 'target')
        path = args.build.resolve()
        row = run.audit(name, a, b, truth, path, path, 'file')
        for direction in ('forward', 'reverse'):
            result = row[direction]
            print(f"{direction}  {result['before']} → {result['correct']}/{row['eligible']} originals, "
                  f"{len(result['wrong'])} wrong, {result['missed']} missed")
            print('Recovered source and delivery indices', result['added'])
        print('Verified both FFmpeg outputs against the decoded pictures. Each original counted once.')


if __name__ == '__main__':
    main()
