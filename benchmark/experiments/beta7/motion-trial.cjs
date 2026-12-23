// SPDX-License-Identifier: LGPL-2.1-or-later
// Compare both orders on the previously surviving proposals and new controls.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {width:w,height:h,original,encode}=require('./first-media.cjs');
const review=require('./motion-review.cjs');
const earlier=require('./short-results.json');
const propose=require('./short-gap.cjs'),guard=require('./short-guard.cjs');
const prev=[...earlier.controls,...earlier.challenge].filter(row=>row.temporal.fresh.length);

function frame(raw,i){return raw.subarray(w*h*i*4,w*h*(i+1)*4);}
const triplet=(raw,at)=>[at-1,at,at+1].map(i=>frame(raw,i));
function delta(raw,control,at){
    const a=frame(raw,at),b=frame(control,at);
    let n=0;
    for(let k=0;k<a.length;k+=4)if(a.readUInt32LE(k)!==b.readUInt32LE(k))n++;
    return n;
}
function patch(src,x,y,xsize,ysize,offset){
    const pixels=Buffer.from(src);
    assert(x>=0 && x+xsize<=w && y>=0 && y+ysize<=h);
    for(let j=y;j<y+ysize;j++)for(let i=x;i<x+xsize;i++)for(let c=0;c<3;c++){
        const p=(j*w+i)*3+c;
        pixels[p]=Math.min(255,Math.max(0,pixels[p]+offset[c]));
    }
    assert(!src.equals(pixels));
    return pixels;
}
function group(tmp,at,profile,visit) {
    const fresh=profile===2, first=profile===0;
    const src=Array.from({length:48},(_,i)=>original(i+[0,40,23][profile]));
    const stem=path.join(tmp,profile+'-'+at+'-');
    const rows=src.flatMap((_,i)=>i===at?[]:[[i,i]]);
    const a=encode(stem+'ref.mp4',src,[17,20,16][profile],false,[17,31,29][profile]);
    const left=triplet(Buffer.from(a.raw,'base64'),at);
    const variants=fresh?['clean','subtle','color','strong']:prev.filter(r=>r.name.endsWith('-'+at)).map(r=>r.name.split('-')[0]);
    assert.equal(variants[0],'clean');
    let control;
    for(const kind of variants){
        const edit=src.slice(), name=kind+'-'+at;
        if(kind!=='clean'){
            const params=fresh?[4+(13*at)%135,7+(9*at)%62,16,11]:
                first?[12+3*at%115,11+7*at%55,12,12]:[19+5*at%109,8+3*at%59,15,13];
            const changes={faint:[16,16,16],dark:[-12,-12,-12],tint:[24,-7,-20],
                subtle:[14,14,14],color:[-19,11,12],strong:[70,70,70]};
            edit[at]=patch(src[at],...params,changes[kind]);
        }
        const b=encode(stem+kind+'.mp4',edit,[29,32,27][profile],false,[23,11,13][profile]);
        const raw=Buffer.from(b.raw,'base64');
        if(kind==='clean')control=raw;
        const different=delta(raw,control,at);
        visit({name,profile,at,a,b,src,edit,ap:stem+'ref.mp4',bp:stem+kind+'.mp4',different,fresh,rows,left,raw});
    }
}
function controls(visit) {
    const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'motion-'));
    try {
        for(const at of [9,13,19,29,36])group(tmp,at,0,visit);
        for(const at of [5,17,41])group(tmp,at,1,visit);
        for(const at of [7,12,21,26,33,39])group(tmp,at,2,visit);
    }finally {fs.rmSync(tmp,{recursive:true,force:true});}
}
module.exports=controls;
if(require.main===module){
    const out=[];
    controls(({name,at,a,b,different,fresh,rows,left,raw})=>{
        const right=triplet(raw,at);
        const trial=(a,b)=>guard(a,b,propose(a,b,rows,w,h),w,h,rows).temporal;
        const pairs=trial(a,b);
        assert.deepEqual(pairs,trial(b,a));
        if(!fresh) {
            const old=prev.find(r=>r.name===name);
            assert.equal(old.delta.different,different);
            assert.deepEqual(old.temporal.fresh,pairs);
        }
        function test(track){
            const result=review(left,right,w,h,track);
            assert.deepEqual(result,review(right,left,w,h,track));
            return result;
        }
        out.push({name,fresh,different,offered:pairs.length===1,fixed:test(false),tracked:test(true)});
    });
    assert.equal(prev.length,16);
    assert.equal(out.length,40);
    if(process.argv[2]){
        assert.deepEqual(out,JSON.parse(fs.readFileSync(process.argv[2])));
        console.log('Verified 16 earlier offers and 24 fresh tests in both directions.');
    }else console.log(JSON.stringify(out));
}
