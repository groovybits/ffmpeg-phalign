// SPDX-License-Identifier: LGPL-2.1-or-later
// Can the other pixel path corroborate proposals for a short gap?
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const {width:w,height:h,sample,groups,encode}=require('./first-media.cjs');
const {deck,measure}=require('./pixel-path.cjs');
const controls=require('./motion-trial.cjs');
const propose=require('./short-gap.cjs'),guard=require('./short-guard.cjs');
const [player,build,driver,trace,expected]=process.argv.slice(2);
const python=(file,...args)=>execFileSync('python3',['-IB',path.join(__dirname,file),...args],{timeout:120000});
python('first-summary.py',trace,'--verify',path.join(__dirname,'first-results.json'));
const recorded=JSON.parse(fs.readFileSync(trace)).cases;
const results=[];
const swap=rows=>rows.map(([i,j,d])=>[j,i,d]);
const hash=rows=>createHash('sha256').update(JSON.stringify(rows)).digest('hex');
const id=([i,j])=>i+','+j;
function add(a,b,base,other){
    const alt=new Set(other.map(id));
    const {wider,temporal}=guard(a,b,propose(a,b,base,w,h),w,h,base);
    // The opposite map must have independently returned this exact coordinate.
    // Neither matcher gets the edit list. Never displace an accepted row.
    const agree=list=>list.filter(r=>alt.has(id(r)));
    const dual=agree(wider), strict=agree(temporal);
    const ordered=[...base,...dual].sort((x,y)=>x[0]-y[0]);
    for(let i=1;i<ordered.length;i++)for(let s=0;s<2;s++)assert(ordered[i-1][s]<ordered[i][s]);
    return {wider,temporal,dual,strict};
}
function run(group,{name,a,b,ap,bp,src,edit},stored,observe){
    let native,web;
    if(stored){
        assert.deepEqual([a.times,b.times],[stored.at,stored.bt]);
        native=stored.native;
        web=stored.outcomes.map(t=>t.before);
    }else{
        native=JSON.parse(python('first-native.py',build,ap,bp));
        const x=deck(a,ap),y=deck(b,bp);
        web=[measure(x,y,'web'),swap(measure(y,x,'web'))];
    }
    const sets={};
    for(const [label,rows,other] of [['native',native,web],['web',web,native]]){
        assert.deepEqual(rows[0],rows[1]);
        const candidates=add(a,b,rows[0],other[0]);
        const rev=add(b,a,swap(rows[1]),swap(other[1]));
        for(const key in rev)assert.deepEqual(candidates[key],rev[key].map(([j,i])=>[i,j]));
        sets[label]={rows:rows[0],...candidates};
    }
    if(observe)observe(native[0],web[0]);
    // Derive identities only after recording all candidate decisions.
    const pictures=[];
    const identity=f=>{
        const k=pictures.findIndex(x=>x.equals(f));
        return k===-1?pictures.push(f)-1:k;
    };
    const left=src.map(identity),right=edit.map(identity);
    if(stored)assert.deepEqual([left,right],[stored.left,stored.right]);
    const unique=(deck,id)=>deck.indexOf(id)===deck.lastIndexOf(id);
    const eligible=left.filter(k=>right.includes(k)&&unique(left,k)&&unique(right,k)).length;
    const classify=([i,j])=>left[i]!==right[j]?'wrong':
        unique(left,left[i])&&unique(right,right[j])?'correct':'ambiguous';
    const row={group,name,eligible};
    for(const [label,{rows,...proposals}] of Object.entries(sets)){
        const failures=rows.filter(r=>classify(r)!=='correct').map(r=>[...r,classify(r)]);
        const correct=rows.length-failures.length;
        const known=new Set(rows.map(id));
        const report={correct,failures,sha256:hash(rows)};
        for(const [key,cs] of Object.entries(proposals)){
            assert(cs.every(p=>!known.has(id(p))));
            report[key]=cs.map(r=>[...r,classify(r)]);
        }
        row[label]=report;
    }
    results.push(row);
    console.error(group,name,row.native.correct,row.web.correct,row.native.dual.length,row.web.dual.length);
    return row;
}
function additional(fixture){
    // Two new moving patterns, one dominated by stationary bars. One clean,
    // one cut and one replacement at each encoding strength.
    for(const quiet of [false,true]){
        const n=64, size=3*w*h;
        const filter=quiet?'smptebars=size=160x90:rate=24':'testsrc=size=160x90:rate=24';
        const raw=execFileSync('ffmpeg',['-v','error','-nostdin','-f','lavfi','-i',filter,
            '-frames:v',String(n),'-threads:v','1','-f','rawvideo','-pix_fmt','rgb24','-'],{maxBuffer:4*1024*1024});
        assert.equal(raw.length,n*size);
        const src=Array.from({length:n},(_,i)=>{
            const frame=Buffer.from(raw.subarray(i*size,(i+1)*size));
            // No frame numbers or invisible tags. Two contrasting moving blocks.
            const x=7+2*i,y=12+Math.round(7*Math.sin(i/4));
            for(let j=0;j<11;j++){
                frame.fill(235,3*(w*(j+y)+x),3*(w*(j+y)+x+10));
                frame.fill(14,3*(w*(j+51)+145-x),3*(w*(j+51)+154-x));
            }
            return frame;
        });
        for(const quality of [24,34])for(const mode of ['same','cut','patch']){
            const name=(quiet?'quiet':'ramp')+'-'+quality+'-'+mode;
            const edit=src.slice();
            if(mode==='cut')edit.splice(17,13);
            if(mode==='patch'){
                const p=Buffer.from(src[37]);
                for(let j=24;j<40;j++)for(let k=3*(w*j+65);k<3*(w*j+81);k++)p[k]=Math.min(255,p[k]+17);
                assert(!src.some(f=>p.equals(f)));
                edit[37]=p;
            }
            const ap=fixture(name+'-a.mp4'),bp=fixture(name+'-b.mp4');
            const a=encode(ap,src,18,false,15),b=encode(bp,edit,quality,false,28);
            run('other',{name,src,edit,a,b,ap,bp});
        }
    }
}
module.exports=run;
if(require.main===module){
    const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'actual-'));
    try {
        const fixture=f=>path.join(tmp,f);
        const [side,count,ga,gb,types]=groups.find(g=>g[0]===27);
        for(const t of types){
            const s=sample(fixture,side,count,ga,gb,t);
            run('edits',{...s,src:s.source},recorded.find(c=>c.name===s.name));
        }
        controls(s=>run(s.fresh?'further':'selected',s));
        additional(fixture);
        if(expected){
            assert.deepEqual(results,JSON.parse(fs.readFileSync(expected)));
            console.log('Verified 64 paired edit and control comparisons');
        }else console.log(JSON.stringify(results));
    }finally {fs.rmSync(tmp,{recursive:true,force:true});}
}
