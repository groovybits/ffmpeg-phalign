"""Compare an intentionally dropped picture with known frame numbers."""
import sys, subprocess, re, tempfile
from pathlib import Path
binary=str(Path(sys.argv[1]).resolve())
with tempfile.TemporaryDirectory() as scratch:
    graph=("testsrc2=s=1920x1080:r=30:d=10,split[a][x];"
           "[x]select='not(eq(n,100))',setpts=N[b];"
           "[a][b]phalign[r][c];[c][r]psnr=stats_file=stats.txt[p]")
    output=subprocess.run([binary,"-nostdin","-nostats","-v","info","-filter_complex",graph,"-map","[p]","-f","null","-"],cwd=scratch,capture_output=True,text=True,timeout=60)
    if output.returncode: raise RuntimeError(output.stderr[-600:])
    rows=[tuple(map(int,r)) for r in re.findall(r"pair=(\d+) reference=(\d+) candidate=(\d+) ", output.stderr)]
    result=Path(scratch,'stats.txt').read_text().splitlines()
    if rows!=[(i,i+(i>=100),i) for i in range(299)] or len(result)!=299 or not all("psnr_avg:inf" in line for line in result):
        raise RuntimeError((len(rows),rows[:1],rows[99:102],len(result)))
    print("1080p30, 300 vs 299. 299 expected index pairs, all pixels equal. Pair 100 =", rows[100][1:])
