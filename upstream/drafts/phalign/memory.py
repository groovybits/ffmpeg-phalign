"""Measure peak resident memory for balanced generated phalign graphs on macOS."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import re, subprocess, sys, threading
binary = str(Path(sys.argv[1]).resolve())
cases=list(product(('1280x720','1920x1080'), ('yuv420p','yuv422p10le'), (2,8,32)))
gate=threading.Barrier(len(cases))
def run(case):
    size, fmt, window = case
    graph=(f'testsrc2=s={size}:r=30:d=10,format={fmt},split[a][b];'
           f'[a][b]phalign=window={window}[r][c];[c][r]psnr[p]')
    command=['/usr/bin/time','-l',binary,'-hide_banner','-nostdin','-nostats',
             '-filter_complex_threads','1','-filter_complex',graph,
             '-map','[p]','-threads','1','-f','null','-']
    gate.wait(timeout=12)
    p=subprocess.run(command,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=60,text=True)
    if p.returncode: raise RuntimeError(p.stderr[-400:])
    peak=int(re.search(r'(\d+)\s+maximum resident set size',p.stderr).group(1))
    pairs=[(int(a),int(b)) for a,b in re.findall(r'pair=\d+ reference=(\d+) candidate=(\d+)',p.stderr)]
    assert pairs and all(a==b for a,b in pairs) and 'average:inf' in p.stderr
    return (*case, len(pairs), round(peak/1048576,2))
with ThreadPoolExecutor(max_workers=len(cases)) as pool:
    for record in pool.map(run,cases): print(*record)
