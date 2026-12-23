// SPDX-License-Identifier: LGPL-2.1-or-later
// Challenge a proposed repair with evidence beyond the closest timestamps.
const assert=require('node:assert/strict');
function residual(x,y,w,h,context) {
    // A local change should survive averaging inside each quarter of
    // a 10x10 box. Isolated speckles and opposite signs do not count.
    const stride=w+1, integral=new Int32Array((h+1)*stride);
    for(let channel=0;channel<4;channel++){
        for(let j=0;j<h;j++){
            let sum=0;
            for(let i=0;i<w;i++){
                const at=4*(j*w+i), q=(j+1)*stride+i+1;
                if(channel<3) sum+=x[at+channel]-y[at+channel];
                else sum+=x[at]-y[at]+2*(x[at+1]-y[at+1])+x[at+2]-y[at+2];
                integral[q]=sum+integral[q-stride];
            }
        }
        const box=q=>integral[q+5*stride+5]-integral[q+5*stride]-integral[q+5]+integral[q];
        const limit=25*(channel===3?4*5:8);
        for(let j=0;j<=h-10;j+=2) for(let i=0;i<=w-10;i+=2){
            const pos=j*stride+i, tl=box(pos);
            if(Math.abs(tl)<=limit)continue;
            const sign=Math.sign(tl);
            if(sign*box(pos+5)<=limit || sign*box(pos+5*stride)<=limit ||
                sign*box(pos+5*stride+5)<=limit)continue;
            if(!context)return true;
            // Require a change from BOTH observed anchors on a patch that
            // remains stable on one deck. A moving area carries no veto.
            const mean=f=>{
                let total=0;
                for(let v=j;v<j+10;v++)for(let u=i;u<i+10;u++){
                    const p=4*(v*w+u);
                    total+=channel<3?f[p+channel]:f[p]+2*f[p+1]+f[p+2];
                }
                return total/(channel===3?400:100);
            };
            const now=[mean(x),mean(y)];
            const refs=context.map(pair=>pair.map(mean));
            for(const s of [0,1]){
                if(refs.every(ref=>Math.abs(now[s]-ref[s])<=2 &&
                    sign*((now[0]-ref[0])-(now[1]-ref[1]))>(channel===3?5:8)))return true;
            }
        }
    }
    return false;
}
function error(x,y,limit=Infinity){
    let sum=0;
    for(let i=0;i<x.length;i+=4){
        for(let c=i;c<i+3;c++)sum+=(x[c]-y[c])**2;
        if(sum>limit)return sum;
    }
    return sum;
}
module.exports=function guard(a,b,proposals,w,h,rows,observe=null) {
    const size=w*h*4;
    const decks=[a,b].map(d=>{
        const raw=Buffer.from(d.raw,'base64');
        assert.equal(raw.length,d.times.length*size);
        return d.times.map((_,i)=>raw.subarray(i*size,(i+1)*size));
    });
    const competing=(deck,i,ref,limit)=>{
        for(let n=Math.max(0,i-16);n<=Math.min(deck.length-1,i+16);n++)
            if(n!==i && error(deck[n],ref,limit)<=limit)return true;
        return false;
    };
    const wider=[], guarded=[], temporal=[];
    for(const [i,j] of proposals){
        const x=decks[0][i],y=decks[1][j],limit=2*error(x,y);
        const repeat=competing(decks[0],i,y,limit) || competing(decks[1],j,x,limit);
        if(repeat && !observe)continue;
        if(!repeat){
            wider.push([i,j]);
            if(!residual(x,y,w,h))guarded.push([i,j]);
        }
        const n=rows.findIndex(r=>r[0]>i);
        assert(n>0 && rows[n][1]>j && rows[n-1][1]<j);
        const refs=rows.slice(n-1,n+1).map(([u,v])=>[decks[0][u],decks[1][v]]);
        const change=residual(x,y,w,h,refs);
        if(observe)observe(i,j,repeat,change);
        if(!repeat && !change)temporal.push([i,j]);
    }
    return {wider,guarded,temporal};
};
