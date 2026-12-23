// SPDX-License-Identifier: LGPL-2.1-or-later
// Recreate the residual errors independently from the actual matcher.
// Check bytes at the change, not only the container digest.
const {sample,encode,width,height}=require('./first-media.cjs');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const records=require('./counter-results.json').filter(c=>c.name.startsWith('left-22-'));
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'patch-'));
const hash=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const raw=file=>execFileSync('ffmpeg',['-nostdin','-v','error','-threads','1','-i',file,
    '-fps_mode','passthrough','-threads:v','1','-pix_fmt','+yuv420p','-f','rawvideo','-'],
    {maxBuffer:4*1024*1024});
const plane=width*height;
function comparison(a,b,k){
    const stride=k?width/2:width, base=k?plane+(k-1)*plane/4:0;
    const size=k?plane/4:plane, scale=k?2:1;
    const top=64/scale,left=16/scale;
    const out={frames:0,center:0,inside:0,peak:0};
    for(let t=0;t<55;t++){
        let n=0;
        for(let p=0;p<size;p++){
            const idx=t*plane*3/2+base+p;
            if(a[idx]===b[idx])continue;
            n++;
            if(t!==22)continue;
            out.center++;
            const x=p%stride,y=Math.floor(p/stride);
            if(x>=left && x<left+16/scale && y>=top && y<top+12/scale){
                out.inside++;
                out.peak=Math.max(out.peak,Math.abs(a[idx]-b[idx]));
            }
        }
        if(n)out.frames++;
    }
    return out;
}
try {
    const dir=name=>path.join(temp,name);
    const {edit,bp}=sample(dir,27,39,19,47,'left');
    assert.equal(edit.length,55);
    const clean=raw(bp), rows=[];
    for(const rec of records){
        const copy=edit.slice(), patch=Buffer.from(edit[22]);
        const offset=rec.name.endsWith('shade')?[-14,-14,-14]:rec.name.endsWith('tint')?[21,-9,-16]:[74,74,74];
        let step=0,changed=0;
        for(let y=64;y<76;y++)for(let x=16;x<32;x++)for(let c=0;c<3;c++){
            const at=3*(y*width+x)+c;
            const v=Math.max(0,Math.min(255,patch[at]+offset[c]));
            step=Math.max(step,Math.abs(v-patch[at]));
            if(v!==patch[at])changed++;
            patch[at]=v;
        }
        copy[22]=patch;
        const file=dir(rec.name+'.mp4');
        encode(file,copy,31,false,47);
        assert.equal(hash(bp),rec.cleanSHA);
        assert.equal(hash(file),rec.editedSHA);
        const pixels=raw(file);
        assert.equal(clean.length,55*plane*3/2);
        assert.equal(pixels.length,clean.length);
        rows.push({name:rec.name,changed,step,planes:[0,1,2].map(k=>comparison(clean,pixels,k))});
    }
    if(process.argv[2])assert.deepEqual(rows,JSON.parse(fs.readFileSync(process.argv[2])));
    else console.log(JSON.stringify(rows,null,2));
}finally{fs.rmSync(temp,{recursive:true,force:true});}
