// SPDX-License-Identifier: LGPL-2.1-or-later
// Offline hypothesis only. Rows and proposals are kept separate.
const assert = require('node:assert/strict');

function prepare({times,raw},w,h) {
    const pixels=Buffer.from(raw,'base64'), unit=4*w*h;
    assert.equal(pixels.length,unit*times.length);
    return times.map((t,i)=>({t,rgb:pixels.subarray(unit*i,unit*(i+1))}));
}

// Compare independent motion in nine regions. Ignore the alpha plane.
function distance(x,y,w,h) {
    const sums=new Float64Array(9);
    for(let j=0;j<h;j++) for(let i=0;i<w;i++){
        const at=4*(j*w+i), zone=3*Math.floor(3*j/h)+Math.floor(3*i/w);
        for(let c=at;c<at+3;c++) sums[zone]+=(x.rgb[c]-y.rgb[c])**2;
    }
    return sums;
}

// A coherent residual in one patch can be tiny relative to the whole picture.
function patch(x,y,w,h) {
    let peak=0;
    for(let top=0;top+8<=h;top+=4) for(let left=0;left+8<=w;left+=4) {
        let total=0;
        for(let j=top;j<top+8;j++){
            const at=4*(w*j+left);
            for(let p=at;p<at+32;p+=4)
                total+=x.rgb[p]+2*x.rgb[p+1]+x.rgb[p+2]-y.rgb[p]-2*y.rgb[p+1]-y.rgb[p+2];
        }
        peak=Math.max(peak,Math.abs(total)/256);
    }
    return peak;
}

module.exports=function propose(a,b,rows,w,h,timing=null,observe=null) {
    const decks=[prepare(a,w,h),prepare(b,w,h)], out=[];
    for(let k=1;k<rows.length;k++){
        const [i,j]=rows[k-1], [endI,endJ]=rows[k], span=endI-i;
        if(span<2 || span>5 || endJ-j!==span)continue;
        const [x,y]=decks.map((d,t)=>d.slice(t?j:i,(t?endJ:endI)+1));
        const tick=x[1].t-x[0].t;
        // An offline caller may supply a separately verified set of timing
        // proposals. Require the whole span. Default checks stay unchanged.
        if(timing!==null){
            if(!Array.from({length:span-1},(_,n)=>(i+n+1)+','+(j+n+1)).every(id=>timing.has(id)))continue;
        }else if(tick<=0 || [x,y].some(seq=>seq.some((f,n)=>n && Math.abs(f.t-seq[n-1].t-tick)>1)))continue;
        const cache=new Map();
        const cost=(u,v)=>{
            const key=8*u+v;
            if(!cache.has(key))cache.set(key,distance(x[u],y[v],w,h));
            return cache.get(key);
        };
        for(let n=1;n<span;n++){
            const own=cost(n,n);
            // Require reciprocal separation from every local alternative in
            // at least two of the same regions, with no strong contrary vote.
            let wins=0,losses=0;
            for(let zone=0;zone<9;zone++){
                let alt=Infinity;
                for(let m=0;m<=span;m++)if(m!==n)
                    alt=Math.min(alt,cost(n,m)[zone],cost(m,n)[zone]);
                if(alt>2*own[zone])wins++;
                if(2*alt<own[zone])losses++;
            }
            if(observe || (wins>=2 && !losses)){
                const peak=patch(x[n],y[n],w,h);
                if(observe)observe(i+n,j+n,wins,losses,peak);
                if(wins>=2 && !losses && peak<=16)out.push([i+n,j+n]);
            }
        }
    }
    return out;
};
