// SPDX-License-Identifier: LGPL-2.1-or-later
const {test}=require('node:test');
const assert=require('node:assert/strict');
const review=require('./flank-review.cjs');
const deck=values=>({
    times:values.map((_,i)=>40000*i),
    raw:Buffer.concat(values.map(v=>Buffer.alloc(8*8*4,v))).toString('base64')
});
function fixture(){
    const x=Array.from({length:22},(_,i)=>10*i);
    const y=[...x.slice(0,10),...x.slice(12)];
    return {x,y,rows:y.map((_,i)=>[i<10?i:i+2,i,0])};
}
function check({x,y,rows},want) {
    const before=JSON.stringify(rows);
    const a=deck(x),b=deck(y);
    assert.deepEqual(review(a,b,rows,8,8),want);
    assert.deepEqual(review(b,a,rows.map(([i,j,d])=>[j,i,d]),8,8),want);
    assert.equal(JSON.stringify(rows),before);
}
test('A clean cut is unchanged',()=>check(fixture(),[]));
test('An identical alternative on either side is ambiguous',()=>{
    const f=fixture();
    f.x[10]=f.x[9];f.x[11]=f.x[12];
    check(f,[[9,'competing-picture'],[10,'competing-picture']]);
});
test('A residual needs eight uninterrupted controls on its own side',()=>{
    const f=fixture();
    f.x[10]=200;f.x[11]=210;f.y[9]=20;
    check(f,[[9,'localized-change']]);
    f.rows.splice(4,1);
    check(f,[]);
});
test('A gap on both streams gives no endpoint vote',()=>{
    const f=fixture();
    f.x[10]=f.x[9];f.rows.splice(10,1);
    check(f,[]);
});
test('Incomplete image data is refused',()=>{
    assert.throws(()=>review(deck([1]),{raw:'',times:[0]},[],8,8));
});
