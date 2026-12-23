// SPDX-License-Identifier: LGPL-2.1-or-later
// Read-only review of a proposed correspondence. Motion is chosen on both
// streams jointly, with no knowledge of the expected edit or its position.
const assert=require('node:assert/strict');
const offsets=[0,-2,2,-4,4];

function findOffset(center,anchor,x,y,w,h) {
    let best=Infinity, chosen=0;
    for(const dy of offsets)for(const dx of offsets){
        if(y+dy<0 || y+8+dy>h || x+dx<0 || x+8+dx>w)continue;
        const offset=4*(w*dy+dx);
        let score=16*(Math.abs(dx)+Math.abs(dy));
        // Every second pixel in each axis. Clip isolated impulses in the cost.
        for(let v=0;v<8 && score<best;v+=2)for(let u=0;u<8;u+=2){
            const p=4*((y+v)*w+x+u);
            for(let s=0;s<2;s++)for(let c=p;c<p+3;c++)
                score+=Math.min(24,Math.abs(center[s][c]-anchor[s][c+offset]));
        }
        if(score<best){best=score;chosen=offset;}
    }
    return chosen;
}

function moments(pair,start,w){
    const sum=new Float64Array(6), squares=new Float64Array(6);
    for(let j=0;j<8;j++)for(let i=0;i<8;i++){
        const p=start+4*(w*j+i);
        for(let s=0;s<2;s++)for(let k=0;k<3;k++){
            const at=3*s+k,value=pair[s][p+k];
            sum[at]+=value;
            squares[at]+=value*value;
        }
    }
    const means=sum.map(v=>v/64);
    const std=squares.map((v,k)=>Math.sqrt(Math.max(0,v/64-means[k]**2)));
    return {means,std};
}

// The readout is the largest coherent departure from both flanks, relative
// to the noise at that location. Require a calm patch on at least one side.
module.exports=function review(a,b,w,h,track=true) {
    assert(w>=8 && h>=8 && w*h<=320*180);
    for(const frames of [a,b]){
        assert.equal(frames.length,3);
        for(const f of frames)assert.equal(f.length,4*w*h);
    }
    const center=[a[1],b[1]], anchors=[[a[0],b[0]],[a[2],b[2]]];
    let peak=0,changed=0,tiles=0;
    for(let y=0;y<=h-8;y+=4)for(let x=0;x<=w-8;x+=4){
        const at=4*(y*w+x), now=moments(center,at,w);
        const sides=anchors.map(pair=>{
            const offset=track?findOffset(center,pair,x,y,w,h):0;
            changed+=Number(offset!==0);tiles++;
            return moments(pair,at+offset,w);
        });
        for(let c=0;c<3;c++){
            const residual=m=>m.means[c]-m.means[3+c];
            const value=residual(now), p=residual(sides[0]), q=residual(sides[1]);
            if((value-p)*(value-q)<=0)continue;
            // A patch changing strongly on both decks is poor evidence.
            const quiet=Math.min(...[c,c+3].map(k=>Math.max(...sides.map(m=>Math.abs(now.means[k]-m.means[k])))));
            const texture=Math.max(...sides.map(m=>Math.min(m.std[c],m.std[3+c])));
            const noise=4+Math.abs(p-q)+quiet+0.25*texture;
            peak=Math.max(peak,Math.min(Math.abs(value-p),Math.abs(value-q))/noise);
        }
    }
    return {score:Math.round(peak*1000),review:peak>1,changed,tiles};
};
