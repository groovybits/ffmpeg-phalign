# SPDX-License-Identifier: LGPL-2.1-or-later
"""Add diagnostic observers to a temporary source copy of the Beta 7 Rust bridge."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import subprocess

HERE = Path(__file__).resolve().parent
PIN = '6117138ec8f0f28098c8e4709f9ea8c7b0402038'


def change(path, marker, insert, *, after=False):
    text = path.read_text()
    if text.count(marker)!=1:
        raise ValueError('Missing or nonunique marker '+marker)
    path.write_text(text.replace(marker, marker+'\n'+insert if after else insert+'\n'+marker))


def observe(root):
    driver = root/'bridge.rs'
    regional = root/'regional.rs'
    search = root/'regional/search.rs'
    change(driver,'        let mut review = regional::recover(','''
        mark2("initial",&fixed);
        mark2("hints",&gaps);''')
    change(regional,'    let mut report = Review::default();','    crate::mark2("fixed",fixed);')
    change(regional,'    if proposed.is_empty() && normalized.is_empty() && program.is_empty() {','''
    crate::mark2("search",&proposed);
    crate::mark2("normalized",&normalized);
    crate::mark2("program",&program);''')
    change(driver,'        let merged = result.map.merge_regional(&review.added);','''
        mark3("offered",&review.added);
        mark3("program_offered",&review.program);
        mark2("repeated",&review.repeats);
        mark2("no_support",&review.unsupported);
        mark2("conflict",&review.conflicts);
        mark2("phase",&review.phase_conflicts);''')
    change(driver,'        result.map.withhold_initial(&review.initial_withheld);',
           '        mark3("merged",&result.map.pairs);')
    change(driver,'        let interior =','        mark3("retained",&result.map.pairs);')
    change(driver,'        let inside =','''
        mark3("interior",&interior);
        mark3("sync",&sync);
        // The standalone CLI merges interior pairs before asking for same-clock pairs.
        // A proposed 2:1 interior requires an off-diagonal anchor, while same-clock
        // requires an entirely diagonal map. Check their mutual exclusion here.
        assert!(interior.is_empty() || sync.is_empty());''')
    change(search,'    let mut keep = noncrossing(primary, &[]);','''
    crate::mark2("visual",&all);
    crate::mark2("primary",&primary);''')
    change(search,'            if r[j].contains(&Some(i)) && visual(&mut a, &mut b, i, j) {','''
            if r[j].contains(&Some(i)) {
                println!("slot [{i},{j}]");
            }''')
    engine = root/'engine.rs'
    change(engine,'    let mut recovered = if opts.temporal {','''
    let track = |label:&str, pairs:&[(usize,usize,u32)]| {
        let run = match mode {
            window::Recovery::Local => "local",
            window::Recovery::Exact => "exact",
            window::Recovery::Sequence => "sequence",
        };
        crate::mark3(&format!("{run}_{label}"),pairs);
    };
    track("walk",&a.pairs);''')
    for marker,stage in [
            ('    let mut picked = if opts.sadd {','temporal'),
            ('    if opts.temporal && opts.sadd {','color'),
            ('    let overlay = opts','anchored'),
            ('    let mut detail = if opts.texture {','overlay'),
            ('    let mut review = opts.check_mixes.then(|| {','texture'),
            ('    let mut context = if opts.context {','screened'),
            ('    // Finish all existing vetoes before extending a sequence.', 'context'),
            ('            context.extend(crate::sequence::recover(', 'anchors'),
            ('    if opts.guard_replays && !a.pairs.is_empty() {','extension'),
            ('    if let Some((left, right)) = guard {','replay'),
            ('    if opts.check_mixes || opts.guard_replays || guard.is_some() {','color_screen')]:
        change(engine,marker,'    track("'+stage+'",&a.pairs);')
    temporal = root/'temporal.rs'
    change(temporal, '    let (left, right, forward, reverse) = compare(a, b, search);','''
    static VISIT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    let local = VISIT.fetch_add(1,std::sync::atomic::Ordering::Relaxed)==0;
    let mut checks = Vec::new();''')
    change(temporal, '        let direct = left[i].index == j','''
        if local { checks.push([i,j,1]); }''')
    change(temporal, '        let d = squared(&a.grids[i], &b.grids[j]) as f64 / SCALE;','''
        if local {
            if direct { checks.push([i,j,2]); }
            if vote.before { checks.push([i,j,3]); }
            if vote.after { checks.push([i,j,4]); }
            checks.push([i,j,5]);
        }''')
    change(temporal, '        if !(spatial || motion)','''
        if local {
            if spatial { checks.push([i,j,6]); }
            if motion { checks.push([i,j,7]); }
            if !displaced(a,b,i,j) { checks.push([i,j,8]); }
            if i==0 || j==0 || transition(&a.grids[i-1..],&b.grids[j-1..]) {
                checks.push([i,j,9]);
            }
            if i+1==n || j+1==m || transition(&a.grids[i..],&b.grids[j..]) {
                checks.push([i,j,10]);
            }
        }''')
    change(temporal,'    // Reject both ends of all crossings, including nested ones.', '''
    if local {
        println!("checks {checks:?}");
        crate::mark3("supported",&extra);
    }''')
    change(temporal,'    // An offset supported by only one or two isolated pictures can', '''
    if local { crate::mark3("cluster",&extra); }''')
    same = root/'regional/normalize/innovation.rs'
    change(same,'    if edges.iter().filter(|&&x| x).count() * 3 < n - 1 {','''
    for (name,bits) in [("consistent",&good),("winner",&winners),("edge",&edges)] {
        crate::mark2(name,&bits.iter().enumerate().filter_map(|(i,&on)|on.then_some((i,i)))
            .collect::<Vec<_>>());
    }''')
    change(driver,'const LIMIT: usize = 2048;', 'include!("stage-driver.rs");',after=True)


def experiment(root):
    temporal = root/'temporal.rs'
    plain = """            || (i > 0 && j > 0 && !transition(&a.grids[i - 1..], &b.grids[j - 1..]))
            || (i + 1 < n && j + 1 < m && !transition(&a.grids[i..], &b.grids[j..]))"""
    trial = """            || !checked_edges(&a.grids, &b.grids, i, j, direct && spatial && d<=0.7)"""
    text = temporal.read_text()
    if text.count(plain)!=1:
        raise ValueError('Unexpected transition code')
    temporal.write_text(text.replace(plain,trial)+'\n'+(HERE/'neighbor.rs').read_text())


def substitute(path, old, new):
    text = path.read_text()
    if text.count(old)!=1:
        raise ValueError('Missing or ambiguous context '+old)
    path.write_text(text.replace(old,new))


def guard_center(root):
    temporal, engine = root/'temporal.rs', root/'engine.rs'
    text = temporal.read_text()
    block = text.index('pub fn resolve(')
    end = text.index(') -> Result<Vec<usize>, String> {',block)
    text = text[:end]+"    center: Option<Center<'_>>,\n"+text[end:]
    temporal.write_text(text+'\n'+(HERE/'neighbor-color.rs').read_text())
    substitute(temporal,'pub fn resolve(', '''#[cfg(test)]
pub fn resolve(a:&Clip,b:&Clip,map:&mut Alignment,search:usize,cutoff:u32)
        -> Result<Vec<usize>,String>{
    resolve_checked(a,b,map,search,cutoff,None)
}

pub(crate) fn resolve_checked(''')
    substitute(temporal,'direct && spatial && d<=0.7)', 'direct && spatial && d<=0.7, center)')
    substitute(temporal,'eligible: bool) -> bool {',"eligible: bool, center: Option<Center<'_>>) -> bool {")
    substitute(temporal,'    localized([&a[i], &b[j]], other)',
               '    localized([&a[i], &b[j]], other) && center.is_some_and(|c| c.clear(i,j))')
    change(engine,'    file_recovery: bool,',"    center: Option<temporal::Center<'_>>,",after=True)
    substitute(engine,'    let local = compare(', '    let local = compare_inner(')
    substitute(engine,'        guard,\n    )?;\n    if !file_recovery {',
        '        guard,\n        if opts.relock { window::Recovery::Sequence } else { window::Recovery::Local },\n        center,\n    )?;\n    if !file_recovery {')
    substitute(engine,'        mode,\n    )?;', '        mode,\n        center,\n    )?;')
    substitute(engine,'opts, guard, mode)', 'opts, guard, mode, None)')
    change(engine,'    mode: window::Recovery,', "    center: Option<temporal::Center<'_>>,",after=True)
    substitute(engine,'temporal::resolve(first, second, &mut a, opts.search, opts.distance)?',
               'temporal::resolve_checked(first, second, &mut a, opts.search, opts.distance, center)?')
    substitute(root/'bridge.rs','&tuning, file_recovery)?;',"""&tuning, file_recovery,
        regional.as_ref().filter(|_|file_recovery).map(|p|temporal::Center {
            pictures:p.sources.map(|d|d.pictures),size:(p.width,p.height)
        }))?;""")
    substitute(root/'main.rs','&tuning, opts.file_recovery)?;',"""&tuning, opts.file_recovery,
        lclock.regional_size().filter(|&size| opts.file_recovery && opts.regional &&
            Some(size)==rclock.regional_size()).map(|size|temporal::Center {
                pictures:[&left.pictures,&right.pictures],size
        }))?;""")


def magnitude_guard(root):
    # Taking the absolute value after averaging lets opposite signs cancel.
    temporal = root/'temporal.rs'
    substitute(temporal, 'i32::from(a[p]) - i32::from(b[p])', 'i32::from(a[p].abs_diff(b[p]))')
    substitute(temporal,'change.unsigned_abs() as usize > 4 * dx * dy', 'change as usize > 3 * dx * dy')


def export(core,root,magnitude):
    # Always create a scratch tree. Never edit an existing source tree.
    root.mkdir()
    data = subprocess.check_output(['git','-C',core,'archive',PIN])
    subprocess.run(['tar','-xf','-','-C',root],input=data,check=True)
    experiment(root)
    guard_center(root)
    with (root/'temporal.rs').open('a') as f:
        f.write('\n'+(HERE/'neighbor-tests.rs').read_text())
    if magnitude:
        magnitude_guard(root)
        with (root/'temporal.rs').open('a') as f:
            f.write((HERE/'neighbor-magnitude.rs').read_text())
    subprocess.run(['rustfmt','--edition','2021','--config','skip_children=true',
                    'bridge.rs','main.rs','temporal.rs','engine.rs'],cwd=root,check=True)


def build(core, output, trial, color, magnitude):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        data = subprocess.check_output(['git','-C',core,'archive',PIN,'--','*.rs'])
        subprocess.run(['tar','-xf','-','-C',root],input=data,check=True)
        (root/'stage-driver.rs').write_bytes((HERE/'stage-driver.rs').read_bytes())
        observe(root)
        if trial or color:
            experiment(root)
        if color:
            guard_center(root)
        if magnitude:
            magnitude_guard(root)
        subprocess.run(['rustc','--edition=2021','-O','-Dwarnings','bridge.rs','-o',output.resolve()],
                       cwd=root,check=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('core',type=Path)
    p.add_argument('output',type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--trial',action='store_true')
    mode.add_argument('--color',action='store_true')
    mode.add_argument('--export',action='store_true')
    p.add_argument('--magnitude',action='store_true')
    args = p.parse_args()
    if args.magnitude and not (args.color or args.export):
        p.error('--magnitude requires --color or --export')
    if args.export:
        export(args.core,args.output,args.magnitude)
    else:
        build(args.core,args.output,args.trial,args.color,args.magnitude)
