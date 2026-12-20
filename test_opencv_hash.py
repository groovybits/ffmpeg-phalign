"""Optional OpenCV oracle for Rust Mean64. No OpenCV in the matcher build."""
import argparse
from pathlib import Path
import json
import shutil
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np

# Only this short reader is built. The hash comes from the supplied checkout.
READER = """
mod mean64;
use std::io::{Read,Write};
fn main(){
    let h=mean64::Mean64::new();
    let mut input=std::io::stdin().lock();
    let mut out=std::io::stdout().lock();
    let mut frame=[0u8;1024];
    while input.read(&mut frame[..1]).unwrap()==1 {
        input.read_exact(&mut frame[1..]).unwrap();
        out.write_all(&h.raw(&frame).to_be_bytes()).unwrap();
    }
}
"""


def measure(reader, images):
    raw = images.tobytes()
    expected = b''.join(cv2.img_hash.pHash(x).tobytes() for x in images)
    got = subprocess.check_output([reader],input=raw,timeout=60)
    assert len(got)==len(expected)==8*len(images)
    diff = np.bitwise_xor(np.frombuffer(expected,np.uint8),np.frombuffer(got,np.uint8))
    return dict(total=len(images),different=int(np.count_nonzero(diff.reshape(-1,8).any(axis=1))),
                differing_bits=int(np.unpackbits(diff).sum()))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('core',type=Path)
    p.add_argument('report',type=Path)
    args=p.parse_args()
    if not __debug__ or args.report.exists():
        p.error('Enable assertions and choose a fresh path')
    rng=np.random.default_rng(83432)
    flat=np.broadcast_to(np.arange(256,dtype=np.uint8)[:,None,None],(256,32,32)).copy()
    random=rng.integers(0,256,(4096,32,32),dtype=np.uint8)
    y,x=np.indices((144,256))
    frames=np.array([((x*3+y*7+10*t)%256) for t in range(128)],dtype=np.uint8)
    linear=np.array([cv2.resize(f,(32,32),interpolation=cv2.INTER_LINEAR_EXACT) for f in frames])
    area=np.array([cv2.resize(f,(32,32),interpolation=cv2.INTER_AREA) for f in frames])
    with TemporaryDirectory() as temp:
        folder=Path(temp)
        shutil.copyfile(args.core/'mean64.rs',folder/'mean64.rs')
        (folder/'reader.rs').write_text(READER)
        reader=folder/'reader'
        subprocess.run(['rustc','--edition=2021','-O','-A','dead_code',folder/'reader.rs',
                        '-o',reader],check=True)
        result={name:measure(reader,images) for name,images in
                [('flat',flat),('random',random),('linear',linear),('area',area)]}
    ph=lambda f:cv2.img_hash.pHash(f).tobytes()
    assert all(ph(a)==ph(b) for a,b in zip(frames,linear))
    result['different_after_resize']=sum(ph(a)!=ph(b) for a,b in zip(area,linear))
    result['opencv']=cv2.__version__
    with args.report.open('x') as out:
        json.dump(result,out,indent=2)
        out.write('\n')
    print(result)


if __name__=='__main__':
    main()
