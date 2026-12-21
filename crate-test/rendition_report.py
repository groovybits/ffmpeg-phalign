# SPDX-License-Identifier: LGPL-2.1-or-later
"""Aggregate rendition_matrix results without filenames or frame fingerprints."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from rendition_matrix import PROFILES, VFR, author, chunks, general, lineage, score


def trials(root):
    seen = None
    table = {}
    for path in sorted(root.glob('*/*.json')):
        expected = VFR if path.parent.name == 'time' else PROFILES
        profiles = sha256(str(expected).encode()).hexdigest()
        item = json.loads(path.read_text())
        if seen is None:
            seen = item['tools']
        assert seen == item['tools'] and profiles == item['settings']
        for recipe, row in item['trials'].items():
            key = (path.parent.name, path.stem, item['source'], recipe)
            assert key not in table
            table[key] = row
    return table


def summary(table):
    rows = defaultdict(Counter)
    keys = defaultdict(Counter)
    for (scale, _, _, name), row in table.items():
        counts = row['scores']
        frames = row['delivered']
        assert counts['correct'] + counts['missed'] == counts['eligible']
        assert counts['correct'] + counts['off_time'] + counts['accepted_ambiguous'] + \
            counts['accepted_modified'] == len(row['pairs']) == counts['accepted']
        assert counts['eligible'] + counts['modified'] + counts['ambiguous'] == counts['frames']
        assert counts['frames'] == frames['frames']
        group = ('altered' if name in ('avc_chroma', 'avc_faint', 'avc_vfr_chroma') else
                 'repeated' if name in ('mpeg2_tff', 'avc_lowdelay') else 'single')
        for label in ('all', 'content/'+group, 'size/'+scale, 'recipe/'+name, 'by_size/'+scale+'/'+name):
            rows[label].update(counts)
            rows[label].update(clips=1, complete=int(counts['eligible'] > 0 and counts['missed'] == 0
                                                     and counts['accepted'] == counts['correct']),
                               withheld=len(row['withheld']))
        gops = [b-a for a, b in zip(frames['keys'], frames['keys'][1:])]
        keys[name].update(gops)
        rows['recipe/'+name].update(interlaced=frames['interlaced'], top_first=frames['top_first'],
                                   keyframes=len(frames['keys']))
        rows['recipe/'+name].update(frames['types'])
    return dict(totals=dict(rows), measured_key_intervals={k:dict(v) for k, v in keys.items()})


def recover(key, new, sources, cache):
    scale, ident, digest, name = key
    settings = VFR if scale == 'time' else PROFILES
    ext, rate, gop, change, codec = next(t[1:] for t in settings if t[0] == name)
    profile_id = sha256(str(settings).encode()).hexdigest()
    path = cache/digest/profile_id/(name+'.'+ext)
    original = (sources['small' if scale == 'time' else scale]/ident/'a.yuv').read_bytes()
    assert sha256(original).hexdigest() == digest
    shape = (1280, 720) if scale == 'high' else (320, 180)
    size = shape[0]*shape[1]*3//2
    decoded = general('-i', path, '-map', '0:v:0', '-threads', '1', '-fps_mode', 'passthrough',
                      '-f', 'rawvideo', '-pix_fmt', 'yuv420p', 'pipe:1')
    assert sha256(decoded).hexdigest() == new['decoded']
    src, output = chunks(original, size), chunks(decoded, size)
    ids, edits = lineage(len(src), change)
    if edits:
        _, edits = author(src, ids, edits, change, shape)
    return src, output, ids, edits


def audit_withheld(table, sources, cache):
    """Score initial decisions against frame provenance in isolation.

    This does not simulate a full rerun without the regional decision.
    """
    audit = Counter(affected=0, correct=0, modified=0, ambiguous=0, off_time=0, total=0)
    for key, row in table.items():
        if not row['withheld']:
            continue
        src, out, ids, edits = recover(key, row, sources, cache)
        pairs = [(i,j,0) for i,j in row['withheld']]
        assert len(set(pairs)) == len(pairs)
        counts = score(src, out, ids, edits, pairs)
        audit.update(affected=1, correct=counts['correct'], modified=counts['accepted_modified'],
                     ambiguous=counts['accepted_ambiguous'], off_time=counts['off_time'],
                     total=counts['accepted'])
    return dict(audit)


def audit_vfr(table, small):
    """Compare the same timeline encoded with and without local chroma edits."""
    counts = Counter()
    for (scale, ident, digest, name), row in table.items():
        if name != 'avc_vfr_chroma':
            continue
        key = (scale, ident, digest, 'avc_vfr')
        if key not in table:
            continue
        original = (small/ident/'a.yuv').read_bytes()
        assert sha256(original).hexdigest() == digest
        source = chunks(original, 320*180*3//2)
        ids, edits = lineage(len(source), 'vfr_chroma')
        _, edits = author(source, ids, edits, 'vfr_chroma', (320, 180))
        assert len(edits) == row['scores']['modified']
        plain, tested = [{j for i,j,d in side['pairs'] if ids[j] == i}
                         for side in (table[key], row)]
        counts.update(clips=1, edits=len(edits), plain_at_edits=len(plain & edits),
                      both_at_edits=len(plain & tested & edits),
                      edited_only=len((tested-plain) & edits),
                      clean_drops=len((plain-tested) - edits),
                      clean_gains=len((tested-plain) - edits))
    return dict(counts)


def delta(before, after, sources, cache):
    assert before.keys() == after.keys()
    totals = Counter(dict(changed=0, gained_correct=0, lost_correct=0, removed_ineligible=0,
                          added_ineligible=0, distance_changes=0))
    for key, old in before.items():
        new = after[key]
        assert old['decoded'] == new['decoded'] and old['delivered'] == new['delivered']
        if new['pairs'] == old['pairs']:
            continue
        totals['changed'] += 1
        src, output, ids, edits = recover(key, new, sources, cache)
        a, b = [{(i,j):d for i,j,d in listing['pairs']} for listing in (old,new)]
        totals['distance_changes'] += sum(a[p] != b[p] for p in a.keys() & b.keys())
        for changed, field, errors in ((a.keys()-b.keys(), 'lost_correct', 'removed_ineligible'),
                                       (b.keys()-a.keys(), 'gained_correct', 'added_ineligible')):
            good = score(src, output, ids, edits, [(i,j,0) for i,j in changed])['correct']
            totals[field] += good
            totals[errors] += len(changed)-good
    return dict(totals)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('report', type=Path)
    ap.add_argument('--baseline', type=Path)
    ap.add_argument('--subset', action='store_true', help='Compare only measured rows of a larger baseline')
    for name in ('small','high','cache'):
        ap.add_argument('--'+name, type=Path)
    args = ap.parse_args()
    if not __debug__:
        ap.error('Run with assertions enabled')
    current = trials(args.report)
    assert current
    report = summary(current)
    if args.baseline or any((args.small, args.high, args.cache)):
        if not all((args.small, args.high, args.cache)):
            ap.error('For an audit provide --small, --high and --cache')
        report['paired_vfr'] = audit_vfr(current, args.small)
        report['initial_withheld'] = audit_withheld(
            current, dict(small=args.small, high=args.high), args.cache)
    if args.subset and not args.baseline:
        ap.error('--subset requires --baseline')
    if args.baseline:
        previous = trials(args.baseline)
        if args.subset:
            assert current.keys() <= previous.keys()
            report['scope'] = dict(measured=len(current), baseline=len(previous),
                                   unmeasured=len(previous)-len(current))
            previous = {key: previous[key] for key in current}
            report['baseline_subset'] = summary(previous)['totals']['all']
        report['change'] = delta(previous, current, dict(small=args.small, high=args.high), args.cache)
    print(json.dumps(report, indent=2, sort_keys=True))
    if args.baseline and any(report['change'][k] for k in ('lost_correct','added_ineligible','distance_changes')):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
