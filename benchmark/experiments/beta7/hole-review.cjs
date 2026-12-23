// SPDX-License-Identifier: LGPL-2.1-or-later
// Only delivered pixels, saved anchors, clocks and timing proposals enter.
const fs=require('node:fs'),assert=require('node:assert/strict');
const propose=require('./short-gap.cjs'),verify=require('./short-guard.cjs');
const {anchors,pts,phase}=JSON.parse(fs.readFileSync(0));
const width=256,height=144;
const [a,b]=pts.map((times,i)=>{
    assert(times.length>0 && times.length<=300);
    const file=process.argv[i+2];
    assert.equal(fs.statSync(file).size,width*height*4*times.length);
    return {times,raw:fs.readFileSync(file).toString('base64')};
});
function screen(x,y,rows,proposals){
    const timing=new Set(proposals.map(p=>p.join(',')));
    const local=propose(x,y,rows,width,height,timing);
    const {wider,temporal}=verify(x,y,local,width,height,rows);
    return {local,wider,temporal};
}
const flip=rows=>rows.map(([i,j])=>[j,i]);
const forward=screen(a,b,anchors,phase), reverse=screen(b,a,flip(anchors),flip(phase));
for(const k in forward)assert.deepEqual(forward[k],flip(reverse[k]));
console.log(JSON.stringify(forward));
