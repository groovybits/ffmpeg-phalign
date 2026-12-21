# SPDX-License-Identifier: LGPL-2.1-or-later
"""Summarize differential checks. Use one direction for scores, both for verification."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--exploratory', action='store_true',
                        help='Include the single mixed control from the rejected first build')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Keep assertions enabled')

    def load(name):
        return json.loads((args.results/(name + '.json')).read_text())

    report = dict(comparisons={}, controls={}, graphs=0)
    for name in ('cadence', 'mixed', 'chips', 'blind', 'confirm', 'fresh', 'pressure', 'novel'):
        group = load(name)
        assert group['group'] == name and group['graphs'] == 6 * group['cases']
        report['graphs'] += group['graphs']
        changed = []
        for case in group.pop('breakdown'):
            removed = case['removed']['assisted']
            assert all(pairs == removed for pairs in case['removed'].values())
            if removed:
                changed.append([case['scene'], case['case'], removed])
        group['changes'] = changed
        for mode in group['scores'].values():
            prior, current = mode['prior'], mode['candidate']
            n = sum(len(row[2]) for row in changed)
            assert prior['correct'] == current['correct']
            assert mode['removed']['accepted'] == mode['removed']['modified'] == n
            assert prior['accepted'] - current['accepted'] == n
            assert mode['locked']['accepted'] + mode['recovery']['accepted'] == prior['accepted']
        report['comparisons'][name] = group
    assert report['graphs'] == 1020
    controls = ['clean', 'fresh', 'novel']
    if args.exploratory:
        controls.append('mixed')
    for name in controls:
        result = load('control-' + name)
        assert result['group'] == name
        fixture = report['comparisons']['cadence' if name == 'clean' else name]
        assert result['fixture'] == fixture['fixture']
        counts = result['totals']
        if name == 'clean':
            assert counts['flagged'] == 0
        else:
            assert counts['lost_correct'] == 0
            assert counts['prior_correct'] == counts['candidate_correct']
            assert counts['prior_target'] == counts['candidate_target']
            assert counts['graphs'] == fixture['scores']['assisted']['removed']['accepted']
            if name == 'fresh':
                assert counts['forced_targets'] == counts['forced_correct_flags'] == 0
            report['graphs'] += counts['graphs']
        report['controls'][name] = counts
    report['limits'] = load('limits')
    report['vmaf'] = load('quality')
    fresh = report['comparisons']['fresh']['scores']['assisted']
    assert sum(report['limits']['removed'].values()) == fresh['removed']['modified']
    assert sum(r['before'] - r['after'] for r in report['vmaf'].values()) == fresh['removed']['modified']
    last = (args.results/'frozen.log').read_text().splitlines()[-1]
    report['frozen'] = json.loads(last)['frozen']
    assert report['frozen'] == json.loads(Path(__file__).with_name(
        'retained-results.json').read_text())['frozen']
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
