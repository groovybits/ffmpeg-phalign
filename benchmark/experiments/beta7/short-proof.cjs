// SPDX-License-Identifier: LGPL-2.1-or-later
// Independently regenerate three indistinguishable center pictures plus
// two nearby positive controls. Inspect the WHOLE encoded and decoded files.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const {width,height,encode,original}=require('./first-media.cjs');
const proof=JSON.parse(fs.readFileSync(process.argv[2]));
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'equivalence-'));
const digest=data=>createHash('sha256').update(data).digest('hex');
const ff=(input,...args)=>execFileSync('ffmpeg',['-v','error','-nostdin','-threads','1',...args],
    {input,maxBuffer:8*1024*1024});
function difference(x,y) {
    let bytes=Math.abs(x.length-y.length);
    for(let i=0;i<Math.min(x.length,y.length);i++)if(x[i]!==y[i])bytes++;
    return {bytes,lengths:[x.length,y.length],clean:digest(x),edited:digest(y)};
}
const out=[];
try {
    for(const [kind,at] of [['faint',19],['dark',5],['dark',41],['faint',13],['dark',17]]){
        const faint=kind==='faint', name=kind+'-'+at;
        const clips=proof[faint?'controls':'challenge'];
        const expected=clips.find(r=>r.name===name).delta.different;
        const frames=Array.from({length:48},(_,i)=>original((faint?0:40)+i));
        const x0=faint?12+3*at%115:19+5*at%109;
        const y0=faint?11+7*at%55:8+3*at%59;
        const edit=Buffer.from(frames[at]);
        for(let v=0;v<(faint?12:13);v++) for(let u=0;u<(faint?12:15);u++){
            for(let channel=0;channel<3;channel++){
                const k=((y0+v)*width+x0+u)*3+channel;
                edit[k]=faint?Math.min(255,edit[k]+16):Math.max(0,edit[k]-12);
            }
        }
        function inspect(pictures,suffix) {
            const file=path.join(dir,name+suffix+'.mp4');
            const decoded=encode(file,pictures,faint?29:32,false,faint?23:11);
            const rgb=Buffer.concat(pictures);
            return {
                rgb, converted:ff(rgb,'-f','rawvideo','-pix_fmt','rgb24','-video_size','160x90',
                    '-framerate','24','-i','pipe:0','-threads:v','1','-pix_fmt','yuv420p','-f','rawvideo','-'),
                mp4:fs.readFileSync(file),
                avc:ff(null,'-i',file,'-map','0:v:0','-c','copy','-bsf:v','h264_mp4toannexb','-f','h264','-'),
                yuv:ff(null,'-i',file,'-threads:v','1','-pix_fmt','yuv420p','-f','rawvideo','-'),
                rgba:Buffer.from(decoded.raw,'base64')
            };
        }
        const clean=inspect(frames,'-clean');
        frames[at]=edit;
        const modified=inspect(frames,'-change');
        const delta=Object.fromEntries(Object.keys(clean).map(k=>[k,difference(clean[k],modified[k])]));
        assert(delta.rgb.bytes>0 && delta.converted.bytes>0);
        const pixels=width*height, start=4*pixels*at;
        let observed=0;
        for(let i=start;i<start+4*pixels;i+=4)
            if(clean.rgba.readUInt32LE(i)!==modified.rgba.readUInt32LE(i))observed++;
        assert.equal(observed,expected);
        out.push({name,observed,delta});
    }
    if(process.argv[3]) {
        assert.deepEqual(out,JSON.parse(fs.readFileSync(process.argv[3])));
        console.log('Verified three center collisions and two distinguishable controls');
    }else console.log(JSON.stringify(out,null,2));
} finally {
    fs.rmSync(dir,{recursive:true,force:true});
}
