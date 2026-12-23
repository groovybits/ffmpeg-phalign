// SPDX-License-Identifier: LGPL-2.1-or-later
// First-pass challenge for the proposed endpoint retry, outside the fixed benchmark.
// The browser receives all pictures and timestamps. Only Node sees their identities.
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join,resolve}=require('node:path');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const bench=resolve(process.argv[2]),ui=join(bench,'tests/ui');
const pin=(path,expected)=>{
    const bytes=readFileSync(path);
    assert.equal(createHash('sha256').update(bytes).digest('hex'),expected);
    return bytes;
};
const code=pin(join(bench,'lab/videobench/bench.js'),'13d2398f1532a70b07d00ac43a22d7fdf63432e03567261715e06c7af6c47515');
const endpoint=pin(join(ui,'edge-retry.mjs'),'bcd1a66ca888c2fca0685be32e74c849b36318c1e36faf3693b05d64f5331f38');
pin(join(bench,'lab/videobench/engine/framealign.wasm'),'b938323401887b262203a7873c5b95426d20e5434db830d8a1988fdc98535271');
const run=require(join(ui,'browser.cjs'));
const {width,height,groups,sample}=require('./first-media.cjs');
const build=resolve(process.argv[3]);
// Optional cross-engine check. Reuse only native rows from a verified run.
const saved=process.argv[4] && resolve(process.argv[4]);
if(saved)execFileSync('python3',['-IB',join(__dirname,'first-summary.py'),saved,
    '--verify',join(__dirname,'first-results.json')]);
const prior=saved && JSON.parse(readFileSync(saved));

const review=require('./flank-review.cjs');
run(async({p,fixture,done,requests})=>{
    const base=new URL('./',p.url()).href;
    await p.route(base+'edge-retry.mjs',r=>r.fulfill({contentType:'text/javascript',body:endpoint}));
    await p.route(base+'bench.js?*',r=>r.fulfill({contentType:'text/javascript',
        body:code.toString()+"\nimport {retryEdge} from './edge-retry.mjs';window.trial={retryEdge,compareWindows};"}));
    await p.reload();await done();
    const engine=p.context().browser();
    const report={engine:engine.browserType().name(),version:engine.version(),reusedNative:!!prior,cases:[]};
    for(const [side,count,ga,gb,types] of groups) {
        for(const type of types) {
            const {name,source,edit,ap,bp,a,b}=sample(fixture,side,count,ga,gb,type);
            const outcomes=await p.evaluate(async({a,b,width,height})=>{
                const {retryEdge,compareWindows}=window.trial;
                function unpack({times,raw}){
                    const str=atob(raw);let i=0;
                    return times.map(timeUs=>{
                        const image=new ImageData(width,height);
                        for(let j=0;j<image.data.length;j++)image.data[j]=str.charCodeAt(i++);
                        return {image,timeUs,interrupted:false};
                    });
                }
                const frames=[unpack(a),unpack(b)],signal=new AbortController().signal;
                const results=[];
                for(const reverse of [false,true]){
                    const parts=reverse?[frames[1],frames[0]]:frames;
                    const rows=await compareWindows(parts,{a:0,b:0},signal);
                    const normalize=rs=>rs.map(r=>reverse?[r.candidate,r.reference,r.distance]:
                        [r.reference,r.candidate,r.distance]);
                    const before=normalize(rows);
                    let probes=0;
                    const trial=await retryEdge(parts,rows,(...args)=>{probes++;return compareWindows(...args);},signal);
                    results.push({before,after:normalize(trial),probes});
                }
                return results;
            },{a,b,width,height});
            const previous=prior?.cases.find(c=>c.name===name);
            const native=previous?previous.native:JSON.parse(execFileSync('python3',
                ['-IB',join(__dirname,'first-native.py'),build,ap,bp]));
            // All decisions precede derivation of source identities.
            for(const [i,pass] of outcomes.entries()){
                const decide=rows=>i?review(b,a,rows.map(([x,y,d])=>[y,x,d]),width,height):review(a,b,rows,width,height);
                pass.webFlags=decide(pass.after);
                pass.nativeFlags=decide(native[i]);
            }
            const identities=[];
            const identity=frame=>{
                const found=identities.findIndex(x=>x.equals(frame));
                return found>=0?found:identities.push(frame)-1;
            };
            const left=source.map(identity), right=edit.map(identity);
            const controls={name,side,count,ga,gb,left,right,at:a.times,bt:b.times,outcomes,native};
            if(previous)assert.deepEqual(controls,previous);
            report.cases.push(controls);
            console.error(name,...outcomes.map(t=>[t.before.length,t.after.length,t.probes].join('/')),
                native?.map(t=>t.length).join('/')||'');
        }
    }
    assert.deepEqual(requests,[]);
    console.log(JSON.stringify(report));
});
