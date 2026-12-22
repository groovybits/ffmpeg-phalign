// SPDX-License-Identifier: LGPL-2.1-or-later
// Logic tests for the retry guard. No stub decision counts as video evidence.
import assert from 'node:assert/strict';
import {bridgeWindows} from './bridge.mjs';

function fixture(gap=3) {
    const rows=Array.from({length:32+gap},(_,reference)=>
        Object.freeze({reference,candidate:reference+5,distance:2}));
    const seq=Array.from({length:rows.length+5},(_,i)=>({timeUs:Math.round(i*1001000/60)}));
    const sequences=[seq.slice(0,-5),structuredClone(seq)];
    return {rows,sequences,base:rows.filter((_,i)=>i<16 || i>=16+gap)};
}
async function test({base,sequences,rows},callsExpected,success=false,edit=()=>{}) {
    let calls=0;
    const signal=new AbortController().signal;
    const compare=async([a,b],starts,s)=>{
        assert.equal(signal,s);
        assert.deepEqual(starts,{a:a[0].timeUs,b:b[0].timeUs});
        assert.equal(a.length,b.length);
        assert(a.length<=300);
        const answer=a.map((_,i)=>({reference:i,candidate:i,distance:2}));
        edit(answer,++calls);
        return answer;
    };
    const output=await bridgeWindows(sequences,base,compare,signal);
    assert.equal(calls,callsExpected);
    assert.deepEqual(output,success?rows:base);
    assert(base.every(row=>output.includes(row)));
}
await test(fixture(),2,true);
await test(fixture(268),2,true);
await test(fixture(269),0);
function tail(gap=3) {
    const f=fixture(gap);
    f.base.length=16;
    f.rows.length-=16;
    f.sequences=f.sequences.map(seq=>seq.slice(0,-16));
    return f;
}
await test(tail(284),2,true);
await test(tail(285),0);
const unbalanced=tail();
unbalanced.sequences[1].pop();
await test(unbalanced,0);
const jumped=tail();
jumped.sequences[0].at(-1).interrupted=true;
await test(jumped,0);
await test(tail(),1,false,answer=>answer.pop());
await test(tail(),1,false,answer=>answer[17].distance=NaN);
for (const change of [
    ({base})=>base.pop(),
    ({base})=>base.shift(),
    ({base})=>base[20]={...base[20],reference:22},
    ({base})=>base[16]={...base[16],candidate:25},
    ({sequences:[a]})=>a[17].interrupted=true,
    ({sequences:[,b]})=>b[22].interrupted=true,
    ({sequences:[,b]})=>b[22].timeUs+=1000,
    ({sequences:[a,b]})=>{a[17].timeUs+=300;b[22].timeUs+=300;},
    ({sequences:[a,b]})=>{a[17].timeUs=a[16].timeUs;b[22].timeUs=b[21].timeUs;}
]) {
    const f=fixture();
    change(f);
    await test(f,0);
}
await test(fixture(),1,false,result=>result.splice(17,1));
await test(fixture(),1,false,result=>result[17].candidate++);
await test(fixture(),2,false,(result,n)=>{if(n===2) result[17].distance++;});
await test(fixture(),2,false,(result,n)=>{if(n===2) result.splice(17,1);});
const {sequences,base}=fixture();
const cancel=new AbortController();
await assert.rejects(bridgeWindows(sequences,base,async([a])=>{
    cancel.abort();
    return a.map((_,i)=>({reference:i,candidate:i,distance:2}));
},cancel.signal),{name:'AbortError'});
console.log('PASS context, offset, count, gap, clock, interruption, two-way agreement and cancellation');
