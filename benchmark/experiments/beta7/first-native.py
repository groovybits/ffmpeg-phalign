# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check CLI/FFmpeg identities, logged source PTS and both output pins."""
import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cadence-repeat'))
from run import run, outputs  # noqa: E402


def pts(path):
    frames = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'frame=best_effort_timestamp', '-of', 'json', path], timeout=30))['frames']
    return [f['best_effort_timestamp'] for f in frames]


def check(build, a, b, cadence=True, profile='regional'):
    # The existing harness checks indices, distances and every YUV byte on
    # both pads. Also verify the source PTS from the same filter invocation.
    decode = outputs._frames
    clocks = {a: pts(a), b: pts(b)}
    results = []
    for reverse, (left, right) in enumerate(((a, b), (b, a))):
        stamps = []

        def with_times(ff, x, y, options=None):
            frames, log = decode(ff, x, y, options)
            if options is not None:
                stamps.extend((int(i), int(j)) for i, j in re.findall(
                    r'pair=\d+ reference=\d+ candidate=\d+ distance=\d+ reference_pts=(-?\d+) candidate_pts=(-?\d+)', log))
            return frames, log

        with patch.object(outputs, '_frames', with_times):
            pairs = run(build, left, right, cadence, profile)['pairs']
        if stamps != [(clocks[left][i], clocks[right][j]) for i, j, _ in pairs]:
            raise ValueError('Source PTS mismatch')
        results.append([[j, i, d] if reverse else [i, j, d] for i, j, d in pairs])
    return results


if __name__ == '__main__':
    print(json.dumps(check(*(Path(s).resolve(strict=True) for s in sys.argv[1:]))))
