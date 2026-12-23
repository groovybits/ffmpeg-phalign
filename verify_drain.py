#!/usr/bin/env python3
"""Check independent downstream consumers without altering the pair policy."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from verify_pair_output import cli, generate

def drain(build, names, audio=False, cut=(None,None), cap=0, reject=None):
    args = [build/'ffmpeg','-hide_banner','-nostdin','-nostats','-filter_complex_threads','1']
    for name in names + (['sound.wav'] * 2 if audio else []):
        args += ['-i', name]
    graph = '[0:v][1:v]' + ('[2:a][3:a]avalign' if audio else 'framealign') + '=relock=1'
    if cap:
        graph += f':max_pairs={cap}'
    graph += '[l][r]' + ('[x][y]' if audio else '')
    labels = []
    for k, label in enumerate(['[l]', '[r]']):
        if cut[k] is not None:
            graph += f';{label}trim=end_frame={cut[k]}[short{k}]'
            label = f'[short{k}]'
        labels.append(label)
    if audio:
        labels.extend(['[x]', '[y]'])
    args += ['-filter_complex',graph]
    for label in labels:
        args.extend(['-map',label])
    proc = subprocess.run(args+['-threads','1','-f','framehash','-'], capture_output=True,
                          text=True,timeout=30)
    pads = [[] for _ in labels]
    for line in proc.stdout.splitlines():
        if line and not line.startswith('#'):
            stream,dts,pts,duration,size,digest = line.split(',')[:6]
            pads[int(stream)].append((int(dts),int(pts),int(duration),int(size),digest.strip()))
    if reject:
        assert proc.returncode>0 and reject in proc.stderr and not any(pads),proc.stderr[-650:]
    else:
        assert not proc.returncode,proc.stderr[-650:]
    return pads

def bounds(build,picture):
    # 192x128 4:2:0, kept small to isolate picture count from pixel limit.
    for count in [2047,2048,2049]:
        with open('long.y4m','wb') as f:
            f.write(b'YUV4MPEG2 W192 H128 F30:1 Ip A1:1 C420jpeg\n')
            for _ in range(count):
                f.write(b'FRAME\n'+picture)
        for names in [['long.y4m','empty.y4m'],['empty.y4m','long.y4m']]:
            reason = '2048 pictures per input' if count>2048 else None
            pads = drain(build,names,reject=reason)
            assert not any(pads)
    return 6

def check(build):
    media = generate()
    total = 0
    for keys in [('lead','master'),('master','lead'),('gap','master'),('master','gap')]:
        names = [key+'.y4m' for key in keys]
        pairs = json.loads(cli(build,names)[0])['pairs']
        assert len(pairs) in (55,60)
        for audio in (False,True):
            expected = drain(build,names,audio)
            for side,key in enumerate(keys):
                frames = [media[key][p[side]] for p in pairs]
                assert expected[side] == [(i,i,1,len(pic),hashlib.sha256(pic).hexdigest())
                                          for i,pic in enumerate(frames)]
            if audio:
                assert expected[2]==expected[3] and sum(r[2] for r in expected[2])==96000
            for ends, cap in [((7,None),0),((None,7),0),((3,7),0),((7,3),0),
                              ((1,1),0),((7,None),37),((None,7),37),((60,60),0)]:
                got = drain(build,names,audio,ends,cap)
                for k in range(2):
                    length = min(cap or len(pairs),ends[k] or len(pairs))
                    assert got[k]==expected[k][:length], (names,audio,ends,cap,k,length,len(got[k]))
                assert got[2:]==expected[2:]
                total+=1
    for audio in (True,False):
        for names in (['empty.y4m','master.y4m'],['master.y4m','empty.y4m']):
            pads=drain(build,names,audio)
            assert not any(pads[:2])
            if audio:
                assert pads[2]==pads[3] and sum(r[2] for r in pads[2])==96000
    print(json.dumps(dict(independent_consumers=total, zero_pair_cases=4,
                          picture_limit_cases=bounds(build,media['empty'][0]))))

if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('Run python3 verify_drain.py PAIR_DIRECTORY')
    build=Path(sys.argv[1]).resolve()
    original=Path.cwd()
    with TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            check(build)
        finally:
            os.chdir(original)
