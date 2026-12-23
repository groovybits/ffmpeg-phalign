// SPDX-License-Identifier: LGPL-2.1-or-later
// Supply only clocks, observed anchors and decoded pixels to both diagnostics.
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
module.exports=function screen(clock,rival,{a,b,ap,bp},w,h,native,web){
    const na=a.times.length,nb=b.times.length;
    const planes=[ap,bp].map(f=>execFileSync('ffmpeg',['-nostdin','-v','error','-threads','1',
        '-i',f,'-fps_mode','passthrough','-threads:v','1','-pix_fmt','+yuv420p','-f','rawvideo','-'],
        {maxBuffer:8*1024*1024,timeout:30000}));
    assert.equal(planes[0].length,na*w*h*3/2);
    assert.equal(planes[1].length,nb*w*h*3/2);
    function probe(rows){
        const anchors=rows.map(([i,j])=>[i,j]);
        const args=[na,nb,rows.length,...a.times,...b.times,...anchors.flat()];
        const phase=JSON.parse(execFileSync(clock,[],{input:args.join(' ')+'\n',timeout:5000}));
        const data=[w,h,na,nb,rows.length,phase.length,...anchors.flat(),...phase.flat()];
        const header=Buffer.alloc(4*data.length);
        data.forEach((v,i)=>header.writeUInt32LE(v,4*i));
        const decisions=JSON.parse(execFileSync(rival,[],{input:Buffer.concat([header,...planes]),timeout:15000}));
        assert.equal(phase.length,decisions.length);
        return phase.map(([i,j],n)=>[i,j,...decisions[n]]);
    }
    return {native:probe(native),web:probe(web)};
};
