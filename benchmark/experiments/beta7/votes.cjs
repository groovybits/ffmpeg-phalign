// SPDX-License-Identifier: LGPL-2.1-or-later
// Keep independent vetoes distinct from the first reason a row was refused.
const assert=require('node:assert/strict'),fs=require('node:fs');
const propose=require('./short-gap.cjs'),guard=require('./short-guard.cjs');
module.exports=function inspect(a,b,anchors,phase,w,h){
    function measure(a,b,rows,positions){
        const reports=new Map();
        const local=propose(a,b,rows,w,h,new Set(positions.map(p=>p.join(','))),(i,j,wins,losses,peak)=>{
            reports.set(i+','+j,{wins,losses,peak});
        });
        assert.equal(positions.length,reports.size);
        // Pass all proposals to the diagnostics, including local failures.
        const result=guard(a,b,positions,w,h,rows,(i,j,repeat,change)=>{
            const r=reports.get(i+','+j);
            assert(r);
            Object.assign(r,{repeat,change});
        });
        const final=local.filter(([i,j])=>result.temporal.some(([u,v])=>u===i&&v===j));
        const data=positions.map(([i,j])=>{
            const r=reports.get(i+','+j);
            const checks=[r.wins<2,r.losses>0,r.peak>16,r.repeat,r.change];
            const first=checks.indexOf(true);
            assert.equal(first===-1,final.some(([u,v])=>i===u&&j===v));
            return {...r,first};
        });
        return data;
    }
    const flip=rs=>rs.map(([i,j])=>[j,i]);
    const observed=measure(a,b,anchors,phase);
    assert.deepEqual(observed,measure(b,a,flip(anchors),flip(phase)));
    return observed;
};
if(require.main===module){
    const input=fs.readFileSync(0), n=input.readUInt32LE();
    const {anchors,phase,pts,w,h}=JSON.parse(input.subarray(4,4+n));
    assert(w===256 && h===144);
    let offset=4+n;
    const [a,b]=pts.map(times=>{
        assert(times.length>0 && times.length<=300);
        const end=offset+w*h*4*times.length;
        const raw=input.subarray(offset,end).toString('base64');
        offset=end;
        return {times,raw};
    });
    assert.equal(offset,input.length);
    console.log(JSON.stringify(module.exports(a,b,anchors,phase,w,h)));
}
