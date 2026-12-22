# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replay successful Rust screening windows and test each supporting slot in isolation."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import suffix
from isolated_donors import (FORWARD, baselines, decode, elementary, ensure, lines, m,
                             positions, recipes, reference, verify as check_targets)

SAVED = HERE/'votes.jsonl'
SOURCE = '88d59495cd44c22da0a95a72b1911ef6cc1415a38f403c2c4dcbff7c290802e5'

# Compile the pinned screen in an isolated driver. Only trace accepted windows.
# A disabled vote does not create new windows or change the original decision.
DRIVER = """
#[derive(Clone, Copy)]
struct Source<'a> { times: &'a [i64], pictures: &'a [u8] }
fn dimensions(w: usize, h: usize, n: usize) -> Option<usize> { Some(w*h*3/2*n) }
mod temporal {
    include!("observe.rs");
}
fn main() {
    use std::io::{stdin, Read};
    let mut raw = Vec::new();
    stdin().read_to_end(&mut raw).unwrap();
    let span = 256*144*3/2*120;
    assert_eq!(raw.len(), 2*span+120);
    // Same clock on both decks, so every offset and offset change is zero.
    let times: Vec<i64> = (0..120).map(|i| i*100100/3).collect();
    let pairs: Vec<_> = (0..120).filter(|&i| raw[2*span+i]==1).map(|i| (i,i,0)).collect();
    let decks = [Source { pictures: &raw[..span], times: &times },
                 Source { pictures: &raw[span..2*span], times: &times }];
    let result = temporal::find(decks, (256,144), &pairs);
    println!("R {:?}",result.iter().map(|p| p.0).collect::<Vec<_>>());
}
"""
TRACE = """
    let mut used = Vec::new();
    let mut needed = Vec::new();
    let mut removed = Vec::new();
    for k in (0..=end).step_by(step) {
        if window[k].is_some_and(|e| pattern.supports(e)) {
            used.push(i+k);
            let mut copy = window;
            copy[k] = None;
            if !supports(&copy[..=end], step, pattern) { needed.push(i+k); }
        }
        if window[k].is_some_and(|e| pattern.excludes(e)) { removed.push(i+k); }
    }
    println!("W [{},{},{},{},{},{:?},{:?},{:?}]",i,view,step,slots,pattern as u8,
             used,needed,removed);
"""
CENTER = """
    if i==35 {
        let v = value[0].unwrap();
        println!("C [{},{}]",(v.slope.abs()*1e9).round() as i64,v.strong);
    }
"""


def compile_probe(root, source):
    ensure(m.sha(source) == SOURCE, 'Expected v49 regional/temporal_mix.rs')
    code = source.read_text().split('#[cfg(test)]')[0].replace('//!', '//')
    for point, extra in [('if supports(&window[..=end], step, pattern) {', TRACE),
                         ('samples[i] = Some((j, delta, value));', CENTER)]:
        ensure(code.count(point) == 1, 'Observation point changed')
        code = code.replace(point, point+extra)
    (root/'observe.rs').write_text(code)
    (root/'probe.rs').write_text(DRIVER)
    path = root/'probe'
    subprocess.run(['rustc', '--edition=2021', '-O', root/'probe.rs', '-o', path], check=True)
    return path


def cases():
    saved = lines(HERE/'isolated-v48.jsonl')
    check_targets(saved, lines(HERE/'isolated-impact.jsonl'))
    edits = list(recipes())
    previous = None
    controls = baselines()
    for n, (item, digest) in enumerate(edits):
        spec = tuple(item['spec'])
        if previous != spec:
            yield 'control', spec, None, item['decoded'][1], controls[spec]
            previous = spec
        yield n, spec, item, digest, saved[n]['result']
    hybrids = lines(suffix.SAVED)
    suffix.verify(hybrids)
    item, digest = edits[suffix.TRIAL]
    for row in hybrids:
        yield 'prefix-'+str(row['end']), tuple(item['spec']), item, digest, row


def trace(probe, decks, result):
    reviewed = positions(result['pairs']) | positions(result['removed'])
    raw = b''.join(decks) + bytes(i in reviewed for i in range(m.N))
    data = dict(windows=[])
    for line in subprocess.check_output([probe], input=raw).decode().splitlines():
        key, payload = line.split(' ', 1)
        value = json.loads(payload)
        if key == 'W':
            data['windows'].append(value)
        elif key == 'C':
            data['center'] = value
        else:
            ensure(key == 'R' and value == sorted(positions(result['removed'])), 'Different map')
            data['checked'] = True
    ensure(data.pop('checked', False), 'Missing final map')
    return data


def generate(args):
    parent = args.out.resolve().parent
    floor = args.floor_gib * 2**30
    m.room(parent, floor)
    a = reference('mobile', args.cache, parent, floor)
    raw = b''.join(a)
    b = list(a)
    for j in FORWARD:
        b[j] = m.mix(a[j], a[j+1], 12)
    with TemporaryDirectory(dir=parent) as folder, args.out.open('x') as stream:
        probe = compile_probe(Path(folder), args.source)
        modified = None
        for name, spec, item, digest, result in cases():
            m.room(parent, floor)
            if name == 'control':
                control = decode(elementary(b, spec))
                ensure(sha256(control).hexdigest() == digest, 'Control changed')
                delivery = control
            else:
                if modified != digest:
                    i = item['target']
                    other = b.copy()
                    other[i] = m.mix(a[i], a[i+item['offset']], 1)
                    test = decode(elementary(other, spec))
                    ensure(sha256(test).hexdigest() == digest, 'Edit changed')
                    modified = digest
                delivery = test
                if isinstance(name, str):
                    ensure(sha256(control).hexdigest() == item['decoded'][1], 'Wrong control')
                    end = result['end']
                    delivery = control.copy()
                    for i in (suffix.COUNTERFACTUALS[end] if end in suffix.COUNTERFACTUALS
                              else range(end+1)):
                        delivery[i] = test[i]
                    ensure(sha256(delivery[40:]).hexdigest() == result['suffix'], 'Suffix changed')
            decks = (raw, delivery.tobytes())
            forward = trace(probe, decks, result)
            ensure(forward == trace(probe, decks[::-1], result), 'Input order difference')
            print(json.dumps(dict(case=name, spec=spec, **forward), separators=(',', ':')),
                  file=stream, flush=True)


def pivotal(row, result):
    veto = positions(result['removed'])
    impact = {}
    ensure(len({tuple(w[:5]) for w in row['windows']}) == len(row['windows']),
           'Duplicate window')
    for start, view, step, slots, pattern, used, needed, removed in row['windows']:
        stop = start + (slots-1)*step
        ensure(0 <= start < stop < 120 and stop-start <= 84 and view in (0, 1, 2)
               and pattern in (0, 1) and (pattern == 0 or view == 0)
               and 2+pattern <= step <= 12 and 7 <= slots <= 8+2*pattern,
               'Incorrect window')
        ensure(all(v == sorted(set(v)) for v in (used, needed, removed))
               and {start, stop} <= set(needed) <= set(used) <= set(range(start, stop+1, step))
               and set(removed) <= set(used) and len(used) >= 7
               and (len(used) != 7 or needed == used), 'Incorrect supporters')
        for target in removed:
            impact.setdefault(target, set(needed)).intersection_update(needed)
    ensure(set(impact) == veto, 'Unexplained veto')
    return {i: keys-{i} for i, keys in impact.items()}


def compare_prefix(rows):
    before, after = [next(row for row in rows if row['case'] == 'prefix-'+str(end))
                     for end in (35, 36)]
    ensure(before['center'] == [43447003, True] and after['center'] == [29966524, False],
           'Expected strength change at 35')
    a = before['windows']
    b = after['windows']
    lost = [w for w in a if w not in b]
    ensure(len(a) == 27 and len(b) == 14 and len(lost) == 13 and
           len({tuple(w[:5]) for w in lost}) == 13 and
           all(35 in w[6] and len(w[5]) == 7 and w[4] == 0 for w in lost)
           and all(35 not in w[5] for w in b), 'Changed window loss')
    ensure(Counter(w[2] for w in lost) == {5: 3, 10: 10}, 'Wrong periods')
    victims = {i for w in lost for i in w[7]} - {i for w in b for i in w[7]}
    ensure(victims == {5, 15, 25, 30, 35, 45, 50, 55, 60, 75, 85, 95, 105},
           'Wrong changes')
    return len(lost), len(victims)


def verify(rows):
    counts = {}
    for row, (name, spec, item, _, result) in zip(rows, cases(), strict=True):
        ensure(row['case'] == name and row['spec'] == list(spec), 'Changed trial')
        weak = pivotal(row, result)
        if name == 'control' or isinstance(name, int):
            group = 'control' if name == 'control' else 'variant'
            extra = set() if item is None else {item['target']}
            for kind, targets in [('clean', set(weak)-set(FORWARD)-extra),
                                  ('recurring', set(weak)&set(FORWARD)),
                                  ('single', set(weak)&extra)]:
                value = counts.setdefault((group, kind), Counter())
                value.update(held=len(targets), dependent=sum(bool(weak[i]) for i in targets),
                             distant=sum(any(abs(i-k) >= 10 for k in weak[i]) for i in targets))
    compare_prefix(rows)
    return counts


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('out', 'cache', 'source'):
        p.add_argument('--'+name, type=Path)
    p.add_argument('--floor-gib', type=int, default=16)
    args = p.parse_args()
    if args.out:
        ensure(args.source and args.cache and args.floor_gib >= 0, 'Missing inputs')
        generate(args)
    rows = lines(args.out or SAVED)
    print('Lost windows and affected pairs', compare_prefix(rows))
    for group, values in verify(rows).items():
        print(*group, dict(values))
    if args.out and SAVED.exists():
        ensure(rows == lines(SAVED), 'Changed observations')
