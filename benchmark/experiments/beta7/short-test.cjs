// SPDX-License-Identifier: LGPL-2.1-or-later
// No player or native changes. Score only the extra, hypothetical rows.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const assert=require('node:assert/strict');
const {groups,width,height,sample,encode,original}=require('./first-media.cjs');
const propose=require('./short-gap.cjs');
const guard=require('./short-guard.cjs');
const raw=JSON.parse(fs.readFileSync(process.argv[2]));
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'short-'));
const fixture=name=>path.join(dir,name);
const result={browser:[],native:[],controls:[],challenge:[]};
function check(a,b,orders,left,right) {
    const reverse=rows=>rows.map(([i,j])=>[j,i]);
    const fresh=propose(a,b,orders[0],width,height);
    assert.deepEqual(fresh,reverse(propose(b,a,reverse(orders[1]),width,height)));
    const kept=guard(a,b,fresh,width,height,orders[0]);
    const other=guard(b,a,reverse(fresh),width,height,reverse(orders[1]));
    for(const k of Object.keys(kept)) assert.deepEqual(kept[k],reverse(other[k]));
    function score(fresh) {
        const used=new Set(orders[0].map(([i,j])=>i+','+j));
        const counts={correct:0,wrong:0,ambiguous:0};
        for(const [i,j] of fresh) {
            assert(!used.has(i+','+j));
            used.add(i+','+j);
            const k=left[i];
            if(k!==right[j])counts.wrong++;
            else if(left.indexOf(k)!==left.lastIndexOf(k)||right.indexOf(k)!==right.lastIndexOf(k))counts.ambiguous++;
            else counts.correct++;
        }
        return {...counts,fresh};
    }
    return {local:score(fresh),wider:score(kept.wider),guarded:score(kept.guarded),temporal:score(kept.temporal)};
}
function changesFromClean(b,clean,index){
    const n=width*height*4;
    const bytes=deck=>Buffer.from(deck.raw,'base64').subarray(index*n,(index+1)*n);
    const x=bytes(b),y=bytes(clean);
    let different=0,peak=0;
    for(let i=0;i<n;i+=4){
        const d=Math.max(...[0,1,2].map(k=>Math.abs(x[i+k]-y[i+k])));
        if(d>0)different++;
        peak=Math.max(peak,d);
    }
    return {different,peak};
}
try {
    const [side,count,ga,gb,types]=groups.find(g=>g[0]===27);
    for(const type of types) {
        const {name,a,b,source,edit}=sample(fixture,side,count,ga,gb,type);
        const c=raw.cases.find(row=>row.name===name);
        assert.deepEqual([a.times,b.times],[c.at,c.bt]);
        const ids=[];
        const identity=f=>{
            const k=ids.findIndex(v=>v.equals(f));
            return k===-1?ids.push(f)-1:k;
        };
        assert.deepEqual([source.map(identity),edit.map(identity)],[c.left,c.right]);
        for(const [key,orders] of [['browser',c.outcomes.map(o=>o.before)],['native',c.native]])
            result[key].push({name,...check(a,b,orders,c.left,c.right)});
    }
    // Independent challenge. Simulate a single missing decision, keeping
    // clocks, anchors and the background intact. No inferred ground truth.
    for(const at of [9,13,19,24,29,36]) {
        const left=Array.from({length:48},(_,i)=>i);
        const src=left.map(original), a=encode(fixture('a'+at+'.mp4'),src,17,false,17);
        const anchors=left.filter(i=>i!==at).map(i=>[i,i]);
        let clean;
        for(const kind of ['clean','neighbor','bright','faint','unrelated','duplicate']) {
            const name=kind+'-'+at;
            const edit=src.slice(), right=left.slice();
            if(kind==='bright'||kind==='faint'){
                const f=Buffer.from(edit[at]);
                const x=12+(3*at)%115, y=11+(7*at)%55;
                for(let j=y;j<y+12;j++)for(let p=3*(width*j+x);p<3*(width*j+x+12);p++)
                    f[p]=Math.min(255,f[p]+(kind==='bright'?112:16));
                assert(!src.some(v=>v.equals(f)));
                edit[at]=f;right[at]=-1;
            }else if(kind==='unrelated'||kind==='neighbor'){
                right[at]=kind==='neighbor'?at-1:at+49;
                edit[at]=original(right[at]);
            }else if(kind==='duplicate'){
                // Same source picture delivered at two nonadjacent timestamps.
                edit[at+6]=src[at];right[at+6]=at;
            }
            const b=encode(fixture(name+'.mp4'),edit,29,false,23);
            const seeds=anchors.filter(([i])=>left[i]===right[i]);
            if(kind==='clean') clean=b;
            result.controls.push({name,...check(a,b,[seeds,seeds],left,right),
                delta:changesFromClean(b,clean,at)});
        }
    }
    // Separate challenges fixed after the local probe. Change GOP, phase,
    // position, contrast, color, repeat offset and compression level.
    for(const at of [5,17,27,32,41]){
        const left=Array.from({length:48},(_,i)=>i+40);
        const src=left.map(original), a=encode(fixture('second'+at+'.mp4'),src,20,false,31);
        let clean;
        for(const kind of ['clean','neighbor','dark','tint','duplicate','bright','clock']){
            const name=kind+'-'+at;
            const edit=src.slice(),right=left.slice();
            if(['dark','tint','bright'].includes(kind)){
                const f=Buffer.from(edit[at]);
                const x=19+(5*at)%109, y=8+(3*at)%59;
                const delta={dark:[-12,-12,-12],tint:[24,-7,-20],bright:[90,90,90]}[kind];
                for(let j=y;j<y+13;j++)for(let p=3*(width*j+x);p<3*(width*j+x+15);p++)
                    f[p]=Math.min(255,Math.max(0,f[p]+delta[p%3]));
                assert(!src.some(v=>v.equals(f)));
                edit[at]=f;right[at]=-1;
            }else if(kind==='neighbor'){
                edit[at]=src[at+1];right[at]=left[at+1];
            }else if(kind==='duplicate'){
                const k=at<24?at+13:at-10;
                edit[k]=src[at];right[k]=left[at];
            }
            const b=encode(fixture('second'+name+'.mp4'),edit,32,false,11);
            if(kind==='clock') b.times[at]+=10000;
            const seeds=left.flatMap((v,i)=>i===at||v!==right[i]?[]:[[i,i]]);
            const trial=check(a,b,[seeds,seeds],left,right);
            if(kind==='clock')assert.equal(trial.local.fresh.length,0);
            if(kind==='clean') clean=b;
            result.challenge.push({name,...trial,delta:changesFromClean(b,clean,at)});
        }
    }
    if(process.argv[3]) {
        assert.deepEqual(result,JSON.parse(fs.readFileSync(process.argv[3])));
        console.log('Verified 12 measured maps per path and 36 original and 35 further challenges');
    }else console.log(JSON.stringify(result,null,2));
} finally {
    fs.rmSync(dir,{recursive:true,force:true});
}
