// SPDX-License-Identifier: LGPL-2.1-or-later
// Offline diagnostic for small RGBA pictures. Never receives the expected edit.
// Flag a pair for review without moving it or inventing a new coordinate.
const assert = require('node:assert/strict');
module.exports = function review(a,b,rows,width,height) {
    const unpack = data => Buffer.from(data.raw,'base64');
    const bytes = width*height*4;
    assert(width>=8 && height>=8 && width*height<=320*180 && bytes>0);
    const decks=[a,b].map(data=>{
        const pixels=unpack(data);
        assert.equal(pixels.length,data.times.length*bytes);
        return data.times.map((_,i)=>pixels.subarray(i*bytes,(i+1)*bytes));
    });
    const error = (x,y) => {
        let sum=0;
        for(let i=0;i<bytes;i+=4) for(let c=0;c<3;c++)sum+=(x[i+c]-y[i+c])**2;
        return sum;
    };
    // Average signed residuals over 8x8 tiles. Give opposite edges from
    // resampling a chance to cancel. Use all three color components.
    function peak([i,j]) {
        const x=decks[0][i],y=decks[1][j];
        let largest=0;
        for(let top=0;top+8<=height;top+=4)for(let left=0;left+8<=width;left+=4){
            let r=0,g=0,b=0;
            for(let dy=0;dy<8;dy++){
                const first=4*((top+dy)*width+left);
                for(let t=first;t<first+32;t+=4){
                    r+=x[t]-y[t];g+=x[t+1]-y[t+1];b+=x[t+2]-y[t+2];
                }
            }
            largest=Math.max(largest,Math.abs(r),Math.abs(g),Math.abs(b));
        }
        return largest/64;
    }
    const flags=[];
    for(let k=1;k<rows.length;k++){
        const delta=[0,1].map(s=>rows[k][s]-rows[k-1][s]);
        if(Math.min(...delta)!==1 || Math.max(...delta)<3 || Math.max(...delta)>269)continue;
        const s=delta[0]>1?0:1;
        for(const [pos,step] of [[k-1,-1],[k,1]]){
            const row=rows[pos], other=decks[1-s][row[1-s]];
            const accepted=error(decks[s][row[s]],other);
            let alternative=Infinity;
            for(let i=rows[k-1][s]+1;i<rows[k][s];i++)
                alternative=Math.min(alternative,error(decks[s][i],other));
            if(alternative<=2*accepted) {
                flags.push([pos,'competing-picture']);
                continue;
            }
            // Require eight consecutive same-side comparisons. Do not
            // borrow evidence across the cut or a second discontinuity.
            const controls=Array.from({length:8},(_,i)=>rows[pos+step*(i+1)]);
            if(!controls.every((r,i)=>r && r[0]===row[0]+step*(i+1) && r[1]===row[1]+step*(i+1))) continue;
            const value=peak(row);
            if(value>32 && value>4*Math.max(...controls.map(peak)))
                flags.push([pos,'localized-change']);
        }
    }
    return flags;
};
