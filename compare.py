"""Compare two same-size local SDR videos using a patched FFmpeg."""
import argparse
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path
import re
import subprocess


def publish_map(out, result):
    """Expose only a complete result. Keep any existing map intact."""
    data = (json.dumps(result, indent=2, allow_nan=False) + '\n').encode()
    with TemporaryDirectory(dir=out, prefix='.map-') as folder:
        staged = Path(folder) / 'result'
        with staged.open('xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.link(staged, out / 'map.json')


def rust_graph(binary, ref, test, out, sadd, *, phash=None, check_mixes=False, recover_overlays=False):
    # Derive the map directly from the input paths used for the second pass.
    flags = ['--temporal']
    if sadd:
        flags.append('--sadd')
    if phash:
        flags.extend(['--phash', phash])
    if check_mixes:
        flags.append('--check-mixes')
    if recover_overlays:
        flags.append('--recover-overlays')
    run = subprocess.run([binary.resolve(strict=True), *flags, ref, test], capture_output=True)
    if run.returncode not in (0, 2):
        raise SystemExit('FrameAlign failed. Check the binary version and input files.\n'
                         + run.stderr.decode(errors='replace')[-500:])
    r = json.loads(run.stdout)
    if r.get('format') != 'framealign/1':
        raise ValueError('Expected a FrameAlign report')
    (out/'framealign.json').write_bytes(run.stdout)
    info = {}
    if phash or check_mixes or recover_overlays:
        settings = r['settings']
        if phash and settings.get('phash') != phash:
            raise ValueError('Unexpected FrameAlign hash method')
        info['settings'] = dict(settings, sadd=sadd)
    if recover_overlays:
        info['overlay'] = r['overlay']
    pairs = []
    gaps = []
    for idx, (a, b, bits) in enumerate(r['pairs']):
        if (type(a) != int or type(b) != int or not 0 <= a < r['left_count']
                or not 0 <= b < r['right_count'] or (idx and
                (a <= pairs[-1]['reference'] or b <= pairs[-1]['candidate']))):
            raise ValueError('Invalid or unordered pair')
        pairs.append(dict(pair=idx, reference=a, candidate=b, distance=bits))
    if check_mixes:
        # A withheld picture cannot participate in a second-pass metric.
        left = {p['reference'] for p in pairs}
        right = {p['candidate'] for p in pairs}
        review = r['possible_mixtures']
        for a, b, _, _ in review:
            if (type(a) != int or type(b) != int or not 0 <= a < r['left_count']
                    or not 0 <= b < r['right_count'] or a in left or b in right):
                raise ValueError('Invalid or overlapping mixture review')
            left.add(a)
            right.add(b)
        info.update(possible_mixtures=review, possible_mixture_count=len(review))
    if sadd:
        for row, diff in zip(pairs, r['sadd']['pairs'], strict=True):
            row['mean_abs_y_cb_cr'] = [v / 64 for v in diff[:3]]
            row['shift_y_cb_cr'] = [v / 64 for v in diff[3:]]
    graph = []
    for side, name in enumerate(('reference', 'candidate')):
        key = ('left', 'right')[side]
        for n, reason in r[key + '_gaps']:
            gaps.append(dict(side=name, index=n, reason=reason))
        runs = []
        for row in pairs:
            i = row[name]
            if runs and runs[-1][1] + 1 == i:
                runs[-1][1] = i
            else:
                runs.append([i, i])
        if len(runs) > 512:
            raise ValueError('Too many sections. Compare a shorter interval.')
        expr = '+'.join(f'between(n,{a},{b})' for a, b in runs) or '0'
        graph.append(f"[{side}:v:0]select='{expr}',settb=expr=1/24,setpts=N[{name[0]}]")
    return graph, pairs, gaps, info



def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ffmpeg', type=Path)
    p.add_argument('reference', type=Path)
    p.add_argument('candidate', type=Path)
    p.add_argument('output', type=Path, help='New directory')
    p.add_argument('--framealign', type=Path, help='Use a Rust FrameAlign binary for a two-pass comparison')
    p.add_argument('--phash', choices=('median63', 'mean64'), help='Select the FrameAlign hash method')
    p.add_argument('--check-mixes', action='store_true', help='Withhold possible blends with FrameAlign')
    p.add_argument('--recover-overlays', action='store_true', help='Try fixed overlay recovery with FrameAlign')
    p.add_argument('--sadd', action='store_true', help='Use chroma to break luma ties and report Y/Cb/Cr changes')
    p.add_argument('--vmaf', action='store_true')
    p.add_argument('--preview', action='store_true')
    p.add_argument('--window', type=int, choices=range(1, 33), default=8)
    args = p.parse_args()
    if (args.phash or args.check_mixes or args.recover_overlays) and not args.framealign:
        p.error('--phash, --check-mixes and --recover-overlays require --framealign')
    ff, ref, test = [str(f.resolve(strict=True)) for f in
                     (args.ffmpeg, args.reference, args.candidate)]
    out = args.output
    out.mkdir(mode=0o700)
    actions = ['psnr=stats_file=psnr.txt', 'ssim=stats_file=ssim.txt']
    if args.vmaf:
        actions.append('libvmaf=log_fmt=json:log_path=vmaf.json:n_threads=2')
    n = len(actions) + int(args.preview)
    mode = ':sadd=1' if args.sadd else ''
    graph = [f'[0:v:0][1:v:0]phalign=window={args.window}{mode}[r][c]']
    pairs, gaps, sections = [], [], []
    observed = {}
    info = {}
    if args.framealign:
        graph, pairs, gaps, info = rust_graph(
            args.framealign, ref, test, out, args.sadd, phash=args.phash,
            check_mixes=args.check_mixes, recover_overlays=args.recover_overlays)
        if not pairs:
            if not info:
                raise SystemExit('No accepted pairs. See framealign.json.')
            result = dict(matcher='framealign', matched=0, gaps=gaps, sections=[], pairs=[], **info)
            publish_map(out, result)
            print('No accepted pairs. See map.json.')
            return 2
    for key in 'rc':
        graph.append(f'[{key}]split={n}' + ''.join(f'[{key}{i}]' for i in range(n)))
    maps = []
    for i, action in enumerate(actions):
        graph.append(f'[c{i}][r{i}]{action}[score{i}]')
        maps.extend(['-map', f'[score{i}]'])
    maps.extend(['-f', 'null', '-'])
    if args.preview:
        graph.append(f'[r{n-1}][c{n-1}]hstack=inputs=2[view]')
        maps.extend(['-map', '[view]', '-c:v', 'ffv1', 'side-by-side.mkv'])
    cmd = [ff, '-nostdin', '-hide_banner', '-nostats', '-n', '-xerror',
           '-i', ref, '-i', test, '-filter_complex', ';'.join(graph), *maps]
    with subprocess.Popen(cmd, cwd=out, stderr=subprocess.PIPE, text=True,
                          errors='replace') as proc:
        for line in proc.stderr:
            if re.match(r'^\[Parsed_phalign_\d+ @ [^]]+\] (pair=|gap |observed )', line):
                fields = dict(re.findall(r'(\w+)=([a-z]+|-?\d+)', line))
                event = {k: int(v) if k != 'side' else v for k, v in fields.items()}
                if 'pair' in event:
                    if args.sadd:
                        for key, prefix in [('mean_abs_y_cb_cr', 'abs'), ('shift_y_cb_cr', 'sum')]:
                            event[key] = [event.pop(f'{prefix}_{plane}') / 64 for plane in ('y', 'cb', 'cr')]
                    pairs.append(event)
                elif 'frames' in event:
                    count = event['frames']
                    observed[event['side']] = dict(frames=count, mean_y_cb_cr=[
                        event[f'total_{p}'] / (64 * count) for p in ('y', 'cb', 'cr')])
                else:
                    gaps.append(event)
            elif 'Error' in line or 'failed' in line:
                print(line.strip())
        if proc.wait():
            raise SystemExit('FFmpeg failed. Check dimensions, filters and input codecs.')
    for idx, row in enumerate(pairs):
        if row['pair'] != idx:
            raise ValueError('Non-contiguous pair index')
        r, c = row['reference'], row['candidate']
        if not sections or r != sections[-1]['ref_last'] + 1 or c != sections[-1]['candidate_last'] + 1:
            sections.append(dict(ref_first=r, candidate_first=c, offset=c-r))
        sections[-1].update(ref_last=r, candidate_last=c)
    if pairs:
        for metric in ('psnr', 'ssim'):
            lines = (out / (metric + '.txt')).read_text().splitlines()
            if len(lines) != len(pairs):
                raise ValueError('Metric count mismatch')
            field = 'psnr_avg' if metric == 'psnr' else 'All'
            for idx, line in enumerate(lines):
                if not line.startswith(f'n:{idx+1} '):
                    raise ValueError('Metric index mismatch')
                value = re.search(r'\b' + field + r':(\S+)', line)[1]
                pairs[idx][metric] = 'inf' if value == 'inf' else float(value)
        if args.vmaf:
            frames = json.loads((out/'vmaf.json').read_text())['frames']
            if [f['frameNum'] for f in frames] != list(range(len(pairs))):
                raise ValueError('VMAF index mismatch')
            for row, frame in zip(pairs, frames):
                row['vmaf'] = frame['metrics']['vmaf']
    result = dict(matcher='framealign' if args.framealign else 'phalign', matched=len(pairs),
                  gaps=gaps, sections=sections, pairs=pairs, **info)
    if observed:
        result['observed'] = observed
    publish_map(out, result)
    print(f'{len(pairs)} pairs, {len(gaps)} skipped pictures, {len(sections)} sections')
    return 0 if pairs else 2


if __name__ == '__main__':
    raise SystemExit(main())
