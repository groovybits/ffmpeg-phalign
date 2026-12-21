# SPDX-License-Identifier: LGPL-2.1-or-later
"""Summarize differential checks. Use one direction for scores, both for verification."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Keep assertions enabled')

    def load(name):
        return json.loads((args.results/(name + '.json')).read_text())

    report = dict(comparisons={}, controls={}, graphs=0)
    for name in ('cadence', 'mixed', 'chips', 'blind', 'confirm', 'fresh'):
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
    assert report['graphs'] == 720
    for name in ('clean', 'restores', 'recovery'):
        result = load(name)
        assert result['group'] == name
        assert result['fixture'] == report['comparisons']['cadence']['fixture']
        counts = result['totals']
        if name == 'clean':
            assert counts['flagged'] == 0
        else:
            assert counts['lost_correct'] == counts['forced_correct_flags'] == 0
            assert counts['prior_correct'] == counts['candidate_correct']
            assert counts['target_prior'] == counts['target_candidate']
            assert counts['target_flagged'] == 0
            report['graphs'] += counts['graphs']
        report['controls'][name] = counts
    report['limits'] = load('limits')
    for name, result in report['limits'].items():
        group = report['comparisons'][name]
        scores = group['scores']['assisted']
        assert result['fixture'] == group['fixture']
        assert sum(result['totals'].values()) == scores['locked']['modified']
        assert result['totals'].get('withheld', 0) == scores['removed']['modified']
    report['vmaf'] = load('quality')
    positions = {scene + '-' + case: len(pairs)
                 for scene, case, pairs in report['comparisons']['cadence']['changes']}
    for name, counts in report['vmaf'].items():
        assert counts['before'] - counts['after'] == positions.get(name, 0)
    last = (args.results/'frozen.log').read_text().splitlines()[-1]
    report['frozen'] = json.loads(last)['frozen']
    assert report['frozen'] == json.loads(Path(__file__).with_name(
        'retained-results.json').read_text())['frozen']
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
