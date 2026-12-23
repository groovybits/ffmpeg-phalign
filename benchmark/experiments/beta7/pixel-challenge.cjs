// SPDX-License-Identifier: LGPL-2.1-or-later
// Re-encode counterfactuals *at actual holes*. All matchers start from scratch.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createHash}=require('node:crypto');
const assert=require('node:assert/strict');
const {width,height,groups,sample,encode}=require('./first-media.cjs');
const compare=require('./dual-map.cjs');
const original=require('./dual-results.json');
const [expected,clock,rival]=process.argv.slice(6);
const screen=rival?require('./rival-probe.cjs'):null;
if(screen)assert(expected&&clock);
const reviewed=[];
const results=[];
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'counterfactual-'));
const equal=(a,b)=>a.length===b.length&&a.equals(b);
const hash=data=>createHash('sha256').update(data).digest('hex');
try {
    const fixture=f=>path.join(tmp,f);
    const [side,count,ga,gb]=groups.find(g=>g[0]===27);
    // Four strict proposals from the native gaps, two from the web gaps
    // and two weaker shared hypotheses from the temporal-only rule.
    for(const [type,sites] of [['left',[10,81,84,13,22]],['right',[19,18,24]]]){
        const s=sample(fixture,side,count,ga,gb,type);
        const baseline=original.find(r=>r.name===s.name);
        const unmodified=fs.readFileSync(s.bp);
        for(const i of sites){
            const j=s.edit.findIndex(f=>f.equals(s.source[i]));
            assert(j>=0);
            const prior={};
            for(const k of ['native','web']){
                const offered=r=>r.some(([x,y,c])=>x===i && y===j && c==='correct');
                prior[k]=offered(baseline[k].strict)?'strict':offered(baseline[k].temporal)?'temporal':'none';
            }
            assert(Object.values(prior).some(x=>x!=='none'));
            for(const [kind,step] of [['shade',[-14,-14,-14]],['tint',[21,-9,-16]],['bright',[74,74,74]]]){
                const name=type+'-'+i+'-'+kind;
                const edit=s.edit.slice(), changed=Buffer.from(edit[j]);
                const x=8+(17*i)%122,y=6+(23*i)%64;
                for(let v=y;v<y+12;v++)for(let u=x;u<x+16;u++)for(let c=0;c<3;c++){
                    const at=3*(v*width+u)+c;
                    changed[at]=Math.min(255,Math.max(0,changed[at]+step[c]));
                }
                assert(!s.source.some(f=>f.equals(changed)));
                edit[j]=changed;
                const bp=fixture(name+'.mp4'),b=encode(bp,edit,31,false,gb);
                const pair={name,a:s.a,ap:s.ap,src:s.source,b,bp,edit};
                const inspect=screen?(native,web)=>reviewed.push({name,
                    ...screen(clock,rival,pair,width,height,native,web)}):null;
                const row=compare('altered',pair,undefined,inspect);
                const file=fs.readFileSync(bp);
                fs.unlinkSync(bp); // Keep only the current delivery on disk.
                const center=deck=>Buffer.from(deck.raw,'base64').subarray(j*width*height*4,(j+1)*width*height*4);
                const sameFile=equal(unmodified,file);
                const sameCenter=equal(center(s.b),center(b));
                if(sameFile)assert(sameCenter);
                assert(row.eligible===baseline.eligible-1);
                results.push({...row,i,j,prior,sameFile,sameCenter,cleanSHA:hash(unmodified),editedSHA:hash(file)});
            }
        }
    }
    assert.equal(results.length,24);
    if(expected){
        assert.deepEqual(results,JSON.parse(fs.readFileSync(expected)));
        if(screen)console.log(JSON.stringify(reviewed));
        else console.log('Verified 24 changed deliveries at eight actual holes.');
    }else console.log(JSON.stringify(results));
}finally {fs.rmSync(tmp,{recursive:true,force:true});}
