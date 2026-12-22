// SPDX-License-Identifier: LGPL-2.1-or-later
// Isolated challenge for a proposed endpoint retry, outside the fixed benchmark.
// Known-good flanking matches are supplied. The center identity stays in Node.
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
const code=pin(join(bench,'lab/videobench/bench.js'),'53da6031c291e6b9100898e32bc803b27aece9a501b2863c869210b0074af5d0');
const endpoint=pin(join(ui,'edge-retry.mjs'),'bcd1a66ca888c2fca0685be32e74c849b36318c1e36faf3693b05d64f5331f38');
pin(join(bench,'lab/videobench/engine/framealign.wasm'),'b938323401887b262203a7873c5b95426d20e5434db830d8a1988fdc98535271');
const run=require(join(ui,'browser.cjs'));
const ff=(args,input)=>execFileSync('ffmpeg',['-nostdin','-v','error','-n','-threads','1',...args],{input,maxBuffer:8*1024*1024});
const width=160,height=90,size=width*height*3;
const ids=Array.from({length:45},(_,i)=>i);
const input=ff(['-f','lavfi','-i','testsrc2=size=160x90:rate=24','-frames:v','46','-f','rawvideo','-pix_fmt','rgb24','-']);
const original=i=>input.subarray(i*size,(i+1)*size);
// A quiet section with only a small moving corner inside a held picture.
function quiet(i) {
    if(i<16||i>28)return original(i);
    const rgb=Buffer.from(original(16));
    for(let y=36;y<48;y++)for(let x=0;x<12;x++){
        const at=3*(width*y+46+3*(i-16)+x);
        rgb[at]=255;rgb[at+1]=255;rgb[at+2]=255;
    }
    return rgb;
}
function encode(path,pictures,crf,jump=false) {
    ff(['-f','rawvideo','-pix_fmt','rgb24','-video_size','160x90','-framerate','24','-i','pipe:0',
        ...(jump?['-vf','setpts=PTS+gte(N\\,16)*3']:[]),'-fps_mode','passthrough',
        '-c:v','libx264','-threads:v','1','-preset','veryfast','-pix_fmt','yuv420p','-g','24',
        '-sc_threshold','0','-bf','2','-crf',String(crf),path],Buffer.concat(pictures));
    const raw=ff(['-i',path,'-fps_mode','passthrough','-threads:v','1','-f','rawvideo','-pix_fmt','rgba','-']);
    assert.equal(raw.length,pictures.length*width*height*4);
    const times=JSON.parse(execFileSync('ffprobe',['-v','error','-select_streams','v:0',
        '-show_entries','frame=best_effort_timestamp_time','-of','json',path])).frames
        .map(r=>Math.round(+r.best_effort_timestamp_time*1e6));
    assert.deepEqual(times,pictures.map((_,i)=>Math.round((i+(jump&&i>=16?3:0))*1e6/24)));
    return {times,raw:raw.toString('base64')};
}
run(async({p,fixture,done,requests})=>{
    const base=new URL('./',p.url()).href;
    await p.route(base+'edge-retry.mjs',r=>r.fulfill({contentType:'text/javascript',body:endpoint}));
    await p.route(base+'bench.js?*',r=>r.fulfill({contentType:'text/javascript',
        body:code.toString()+"\nimport {retryEdge} from './edge-retry.mjs';window.trial={retryEdge,compareWindows};"}));
    await p.reload();await done();
    const engine=p.context().browser();
    const report={engine:engine.browserType().name(),version:engine.version(),cases:[]};
    for(const [name,long,kept,short,jump] of [
        ['left',ids,16,16,false],['right',ids,28,28,false],
        ['quiet-left',ids,16,16,false],['quiet-right',ids,28,28,false],
        ['duplicate',ids.map(i=>i===28?16:i),null,16,false],
        ['hold',ids.map(i=>i>=16&&i<=28?16:i),null,16,false],
        ['clock-step',ids,null,16,true],['unrelated-center',ids,null,45,false]
    ]){
        const render=name.startsWith('quiet')?quiet:original;
        const before=long.map(render), after=[...before.slice(0,16),render(short),...before.slice(29)];
        assert.equal(before.filter(b=>b.equals(after[16])).length,kept!==null||jump?1:name==='duplicate'?2:name==='hold'?13:0);
        const a=encode(fixture(name+'-a.mp4'),before,14);
        const b=encode(fixture(name+'-b.mp4'),after,25,jump);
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
                const parts=reverse?[frames[1],frames[0]]:frames,rows=[];
                for(const end of [false,true]){
                    const flanks=parts.map(s=>end?s.slice(-16):s.slice(0,16));
                    const check=await compareWindows(flanks,{a:flanks[0][0].timeUs,b:flanks[1][0].timeUs},signal);
                    if(check.length!==16 || check.some((r,i)=>r.reference!==i||r.candidate!==i))
                        throw Error('anchor not confirmed');
                    rows.push(...check.map((r,i)=>({...r,reference:i+(end?parts[0].length-16:0),
                        candidate:i+(end?parts[1].length-16:0)})));
                }
                const trial=await retryEdge(parts,rows,compareWindows,signal);
                const lost=rows.filter(r=>!trial.includes(r)).length;
                const added=trial.filter(r=>!rows.includes(r)).map(r=>reverse?[r.candidate,r.reference,r.distance]:
                    [r.reference,r.candidate,r.distance]);
                results.push({reverse,lost,added});
            }
            return results;
        },{a,b,width,height});
        report.cases.push({name,kept,outcomes});
        console.error(name,JSON.stringify(outcomes));
    }
    assert.deepEqual(requests,[]);
    console.log(JSON.stringify(report,null,2));
    for(const {name,kept,outcomes} of report.cases){
        assert.deepEqual(outcomes[0].added,outcomes[1].added,name+' direction');
        for(const {lost,added} of outcomes) {
            assert.equal(lost,0);
            assert.equal(added.length,kept===null?0:1,name);
            if(added.length) assert.deepEqual(added[0].slice(0,2),[kept,16],name);
        }
    }
});
