// SPDX-License-Identifier: LGPL-2.1-or-later
const assert=require('node:assert/strict');
const {test}=require('node:test');
const propose=require('./short-gap.cjs');
const w=48,h=32;
const a={raw:Buffer.concat([0,60,110,170,230].map(v=>Buffer.alloc(4*w*h,v))).toString('base64'),
    times:[0,33000,67000,100000,133000]};
const anchors=[[0,0],[3,3],[4,4]];
const run=(x,y,approved)=>propose(x,y,anchors,w,h,approved);
test('The default clock still rejects uneven intervals',()=>{
    assert.deepEqual(run(a,a),[]);
    const b={...a,times:[0,33000,66000,99000,132000]};
    assert.deepEqual(run(b,b),[[1,1],[2,2]]);
});
test('The independent timing pool must cover the entire gap',()=>{
    assert.deepEqual(run(a,a,new Set(['1,1'])),[]);
    assert.deepEqual(run(a,a,new Set(['1,1','2,2'])),[[1,1],[2,2]]);
});
test('Timing cannot create a picture match by itself',()=>{
    const b={...a,raw:Buffer.alloc(5*4*w*h).toString('base64')};
    assert.deepEqual(run(a,b,new Set(['1,1','2,2'])),[]);
});
