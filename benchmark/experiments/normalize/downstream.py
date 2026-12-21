# SPDX-License-Identifier: LGPL-2.1-or-later
"""Verify graph scores against the same original pixels selected by the CLI."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bench
import compare
import media as m


def metrics(ff, root, inputs, align, size='256x144'):
    graph = ('[0:v][1:v]framealign='+compare.OPTIONS+':regional_recovery=1[a][b];' if align else '')
    a,b = ('a', 'b') if align else ('0:v', '1:v')
    graph += (f'[{a}]split=3[ar][as][av];[{b}]split=3[br][bs][bv];'
              '[br][ar]psnr=stats_file=p.log[p];[bs][as]ssim=stats_file=s.log[s];'
              "[bv][av]libvmaf=model='version=vmaf_v0.6.1neg':n_threads=1:"
              "log_fmt=json:log_path=q.json[v]")
    cmd = [ff, '-nostdin', '-v', 'error', '-xerror', '-filter_complex_threads', '1']
    for file in inputs:
        flags = [] if align else ['-f','rawvideo','-s',size,'-pix_fmt','yuv420p']
        cmd.extend(['-threads','1', *flags, '-i', file])
    cmd.extend(['-filter_complex',graph,'-map','[p]','-map','[s]','-map','[v]','-f','null','-'])
    subprocess.run(cmd, cwd=root, check=True, timeout=120)
    frames = json.loads((root/'q.json').read_text())['frames']
    return [(root/f).read_text().splitlines() for f in ('p.log','s.log')] + [
        [(r['frameNum'],r['metrics']['vmaf']) for r in frames]]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidate', type=Path, nargs=2, required=True, metavar=('CLI','FFMPEG'))
    p.add_argument('--cache', type=Path)
    p.add_argument('--offline', action='store_true')
    args = p.parse_args()
    cli, ff = [f.resolve(strict=True) for f in args.candidate]
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        ref = m.decode(m.source(bench.BY_ID['bus'],args.cache,root,args.offline,16*2**30),m.N,True)
        for case in ('levels','ticker'):
            folder = root/case
            folder.mkdir()
            data, _, ar, br, *_ = m.progressive(ref,case)
            paths = [folder/'a.mkv',folder/'b.mkv']
            m.encode(ref,ar,paths[0],'identity')
            m.encode(data,br,paths[1],case)
            decks = [m.decode(x,m.N) for x in paths]
            pairs = compare.run(cli,ff,'regional',paths,decks,folder)
            m.ensure(pairs and all(i == j for i,j in pairs),case+' incorrect or empty')
            raw = [folder/'a.yuv',folder/'b.yuv']
            for k,f in enumerate(raw):
                f.write_bytes(b''.join(decks[k][r[k]] for r in pairs))
            direct = folder/'direct'
            direct.mkdir()
            actual = metrics(ff,folder,paths,True)
            expected = metrics(ff,direct,raw,False)
            m.ensure(actual == expected and all(len(t) == len(pairs) for t in actual),
                     case+' downstream regression')
            print(case, len(pairs), 'PSNR, SSIM and VMAF NEG per-frame records agree')


if __name__ == '__main__':
    main()
