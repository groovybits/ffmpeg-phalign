# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rebuild the later Crew example and verify the coordinates entering VMAF."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from moving_controls import CHALLENGES, compare, ensure, fixture, lines, m, reference


def check(root, build, paths, row):
    graph = (f'[0:v][1:v]framealign={compare.OPTIONS}:regional_recovery=1:cadence_recovery=1[a][b];'
             '[b][a]libvmaf=log_fmt=json:log_path=score.json:n_threads=1[q]')
    for direction in (1,-1):
        a,b = paths[::direction]
        with TemporaryDirectory(dir=root) as folder:
            result = subprocess.run([build/'ffmpeg','-nostdin','-hide_banner','-nostats','-xerror',
                '-filter_complex_threads','1','-i',a,'-i',b,'-filter_complex',graph,
                '-map','[q]','-f','null','-'],cwd=folder,capture_output=True,timeout=90,check=True)
            pairs = [[int(x[1]),int(x[2])][::direction]
                     for x in re.findall(compare.PAIR,result.stderr.decode())]
            frames = json.loads(Path(folder,'score.json').read_text())['frames']
            ensure(pairs == row['pairs'] and len(frames) == len(pairs), 'Unexpected quality inputs')
            print(a.name,'to',b.name,len(frames),'VMAF samples,',row['stats']['correct'],'clean')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('cache','build','out'):
        parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--floor-gib',type=int,default=16)
    args = parser.parse_args()
    ensure(args.floor_gib >= 0,'Invalid floor')
    root = args.out.resolve()
    root.mkdir()
    floor = args.floor_gib * 2**30
    m.room(root,floor)
    sample, = [r for r in lines(HERE/'moving-controls.jsonl')
               if r['title']=='crew' and r['trial']=='back']
    spec, = [t for t in CHALLENGES if t[0]=='back']
    edits, clean = fixture(spec)
    ensure((edits,clean) == (sample['edits'],sample['clean']), 'Changed recipe')
    a = reference('crew',args.cache,root,floor)
    b = list(a)
    for i in edits:
        b[i] = m.mix(a[i],a[i+spec[4]],spec[3])
    paths = [root/'reference.mkv',root/'encoded.mkv']
    m.encode(a,m.CLOCK,paths[0],'identity')
    m.encode(b,m.CLOCK,paths[1],spec[-1])
    ensure([sha256(b''.join(m.decode(p,m.N))).hexdigest() for p in paths] == sample['decoded'],
           'Changed inputs')
    check(root,args.build.resolve(),paths,sample['v45'])


if __name__ == '__main__':
    main()
