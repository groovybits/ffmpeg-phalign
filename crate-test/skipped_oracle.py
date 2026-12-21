# SPDX-License-Identifier: LGPL-2.1-or-later
"""Score authored positions on the new chips even if the matcher withheld them."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from skipped_probe import cadence_verify, new_inputs, probe, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bridge', type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    sys.path.insert(0, str(args.bridge))
    from test_replays import decode
    report = json.loads(args.report.read_text())
    digest = sha256()
    stats = {}
    for spec, video, sound in new_inputs():
        digest.update(json.dumps(spec, sort_keys=True).encode())
        for arr in (*video, *sound):
            digest.update(arr.tobytes())
        pts = spec['pts_ms']
        with TemporaryDirectory() as folder:
            paths = [cadence_verify.encode(Path(folder), *row) for row in
                     zip('ab', video, sound, pts, spec['crf'], strict=True)]
            raw = [decode(p) for p in paths]
        assert list(map(len, raw)) == list(map(len, video))
        # Only this diagnostic knows the path. Neither position nor dose enters
        # the matcher. Pool negatives from the same delivery, including clean runs.
        for j, i in enumerate(spec['ids']):
            changed = j in spec['altered']
            label = spec['case'].split('@')[0].lstrip('+-') if changed else 'clean'
            bucket = stats.setdefault(label, Counter())
            hits = probe(raw, pts, i, j)
            backwards = probe(raw[::-1], pts[::-1], j, i)
            assert hits == {(1-s, d): v for (s, d), v in backwards.items()}
            scores = summary(hits)
            bucket.update(total=1, supported=int(bool(scores['supported'])))
            for k in ('direct', 'temporal'):
                threshold = report['screen'][k]['largest_control_ppm']
                bucket[k+'_above_control'] += int(scores[k] > threshold)
                bucket[k+'_above_4pct'] += int(scores[k] > 40_000)
                if changed:
                    correct = hits.get((0, spec['direction']))
                    opposite = hits.get((0, -spec['direction']))
                    stronger = correct and correct[k] > max(0, opposite[k] if opposite else 0)
                    bucket[k+'_correct_sign_above_4pct'] += int(bool(stronger and correct[k] > 40_000))
    assert digest.hexdigest() == report['fresh_sha256']
    assert sum(bucket['total'] for bucket in stats.values()) == 20*48
    print(json.dumps(dict(fixture=digest.hexdigest(), by_percent=stats), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
