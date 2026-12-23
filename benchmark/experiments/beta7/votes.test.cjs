// SPDX-License-Identifier: LGPL-2.1-or-later
const assert=require('node:assert/strict');
const {test}=require('node:test');
const inspect=require('./votes.cjs');
const guard=require('./short-guard.cjs');
const propose=require('./short-gap.cjs');
const w=32,h=24;
const deck=(...v)=>({raw:Buffer.concat(v.map(k=>Buffer.alloc(4*w*h,k))).toString('base64'),
    times:v.map((_,i)=>i*40000)});
const anchors=[[0,0],[2,2],[3,3]],phase=[[1,1]];
test('A repeated, altered site can fail several independent checks',()=>{
    const a=deck(50,50,50,50), b=deck(50,80,50,50);
    const [r]=inspect(a,b,anchors,phase,w,h);
    assert.deepEqual(r,{wins:0,losses:9,peak:30,repeat:true,change:true,first:0});
});
test('Observation keeps the default output for success, weak votes and a distant repeat',()=>{
    const a=deck(10,85,140,200);
    for(const b of [a,deck(10,145,140,200),deck(10,85,140,85)]){
        const [r]=inspect(a,b,anchors,phase,w,h);
        const local=propose(a,b,anchors,w,h);
        assert.deepEqual(local,propose(a,b,anchors,w,h,null,()=>{}));
        const result=guard(a,b,phase,w,h,anchors);
        assert.deepEqual(result,guard(a,b,phase,w,h,anchors,()=>{}));
        assert.equal(r.first<0,Boolean(local.length&&result.temporal.length));
    }
    assert.equal(inspect(a,deck(10,85,140,85),anchors,phase,w,h)[0].first,3);
});
test('A partial or duplicated phase list cannot be counted',()=>{
    const a=deck(10,85,140,200);
    assert.throws(()=>inspect(a,a,[[0,0],[3,3]],phase,w,h));
    assert.throws(()=>inspect(a,a,anchors,[...phase,...phase],w,h));
});
