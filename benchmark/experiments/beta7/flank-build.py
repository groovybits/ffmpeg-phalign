# SPDX-License-Identifier: LGPL-2.1-or-later
"""Use the same observer and pin as the stage trace. Only the scratch tree is changed."""
import argparse
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE/'stage-build.py'))


def build(core,driver):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        data = subprocess.check_output(['git','-C',core,'archive',base['PIN'],'--','*.rs'])
        subprocess.run(['tar','-xf','-','-C',root],input=data,check=True)
        (root/'stage-driver.rs').write_bytes((HERE/'stage-driver.rs').read_bytes())
        (root/'flank-window.rs').write_bytes((HERE/'flank-window.rs').read_bytes())
        base['observe'](root)
        path = root/'regional/normalize/innovation.rs'
        with path.open('a') as f:
            f.write('\ninclude!("../../flank-window.rs");\n')
        base['substitute'](path,'''    (0..n)
        .filter(|&i| {
            winners[i] && !done[i] && !left[i] && !right[i] && {
                let lo = if i == 0 { 0 } else { (i - 1).min(n - 3) };
                edges[lo] && edges[lo + 1] && winners[lo..lo + 3].iter().all(|&v| v)
            }
        })''','''    candidates(&winners,&edges,&done,&left,&right).into_iter()''')
        subprocess.run(['rustc','--edition=2021','-O','-Dwarnings','bridge.rs','-o',driver.resolve()],
                       cwd=root,check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('core',type=Path)
    p.add_argument('driver',type=Path)
    args=p.parse_args()
    build(args.core,args.driver)
