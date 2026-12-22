// SPDX-License-Identifier: LGPL-2.1-or-later
// No network, decoder, generated media or third-party dependencies.
import assert from 'node:assert/strict';
import {plan} from './bounded.mjs';

const MiB=1024*1024;
const rows=(n,size=1)=>Array.from({length:n},(_,i)=>({us:i,size,key:i===0}));
const all=(r,w=1,h=1)=>plan(r,0,r.length,w,h);
const rejected=(fn,message)=>assert.throws(fn,{name:'RangeError',message});
const test=rows(6);
[test[1].us,test[4].us]=[test[4].us,test[1].us];
test[2].key=true;
assert.deepEqual(plan(test,1,4,12,10),
    {count:3,first:2,last:4,width:12,height:10,preview:1440,compressed:3,maxOutstanding:3});
assert.equal(plan(test,4,5,1,1).first,0);
rejected(()=>plan(test,6,7,1,1),'empty');
rejected(()=>plan(test,1,1,1,1),'window');
rejected(()=>plan(test,0,Infinity,1,1),'window');
rejected(()=>all(test,321,180),'grid');
assert.equal(all(rows(4096),64,64).preview,64*MiB);
rejected(()=>all(rows(4097)),'pictures');
rejected(()=>all(rows(4096),65,64),'preview bytes');
assert.equal(all(rows(291),320,180).count,291);
rejected(()=>all(rows(292),320,180),'preview bytes');
const long=rows(4096);
const fit=plan(long,0,4096,180,320,true);
assert.equal(fit.count,4096);
assert.equal(fit.width,48);
assert.equal(fit.height,85);
assert(fit.preview<=64*MiB);
assert.deepEqual(plan(test,1,4,180,320,true),plan(test,1,4,180,320));
rejected(()=>plan(long,0,4096,32,500,true),'preview dimensions');
const lead=rows(602);
assert.equal(plan(lead,600,601,1,1).first,0);
rejected(()=>plan(lead,601,602,1,1),'preroll');
const sparse=rows(4697);
[sparse[1].us,sparse.at(-1).us]=[sparse.at(-1).us,sparse[1].us];
rejected(()=>plan(sparse,0,2,1,1),'decode span');
assert.equal(all(rows(2,4*MiB)).maxOutstanding,8*MiB);
rejected(()=>all(rows(3,3*MiB)),'outstanding bytes');
const backlog=rows(25);
backlog[0].size=backlog[24].size=4*MiB;
rejected(()=>all(backlog),'outstanding bytes');
backlog[24].size-=22;
assert.equal(all(backlog).maxOutstanding,8*MiB);
assert.equal(all(rows(128,MiB/4)).compressed,32*MiB);
rejected(()=>all(rows(129,MiB/4)),'compressed bytes');
console.log('PASS budget boundaries, decode order, preroll and sparse clocks');
