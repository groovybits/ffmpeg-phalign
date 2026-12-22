// SPDX-License-Identifier: LGPL-2.1-or-later
// Offline instrumented test. Only generated, SDR, unfragmented AVC.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {readFileSync} = require('node:fs');
const {join, resolve} = require('node:path');
const {createHash} = require('node:crypto');
const bench = resolve(process.argv[2]);
const ui = join(bench,'tests/ui');
const {signature,identify}=require(join(ui,'picture-oracle.cjs'));
const immediate=process.argv[3]==='--immediate-retry';
const fallbackOnly=process.argv[3]==='--fallback' || immediate;
if (process.argv[3] && !fallbackOnly) throw Error('unknown experiment');
const digest=(file,hash)=>{
    const bytes=readFileSync(file);
    assert.equal(createHash('sha256').update(bytes).digest('hex'),hash);
    return bytes;
};
const generator=join(ui,'phone-fixtures.sh');
digest(generator,'f9d855d9a6888f8bcdb0fcd63e4ca2ae3e5cebf3b7a9ea7885e10e8ccfb742be');
digest(join(__dirname,'clock.mjs'),'9fa2e10c3cfc2f6f771ce5f7327abbfdf3ca028cfcb16e7c293b15e99af8f052');
let js=digest(join(bench,'lab/videobench/bench.js'),
    'd02cb44773c8181bf151901f507ad64ebff298dd95b53d380cea2a1ec9e93acc').toString();
function once(a,b) {
    assert.equal(js.split(a).length,2,a);
    js=js.replace(a,()=>b);
}

// Observe the original number strip on the exact previews *after* matching.
function observe(sequences) {
    window.ids=sequences.map(seq=>seq.map(({timeUs,image:{data,width,height}})=>{
        let id=0;
        for(let bit=0;bit<11;bit++) {
            const x=Math.floor(width*(12+24*bit)/270), y=Math.floor(height*14/480);
            if(data[4*(y*width+x)]>128) id|=1<<bit;
        }
        return [timeUs,id];
    }));
}

// A declined direct pass needs a fresh video element. Retrying playback
// on the original can skip the first presentation callback. Keep the
// decision scoped to this job and deck, including any later rate retry.
once('function capture(file,', `class RetryOrdinary extends Error {}
const playbackOnly = new WeakMap();
function capture(file,`);
once('let clip = await read(.5);',`let clip;
                try { clip=await read(.5); }
                catch (error) {
                    if (!(error instanceof RetryOrdinary)) throw error;
                    check(signal);
                    clip=await read(.5);
                }`);
once('        function finish(err) {', '        let probeController;\n        function finish(err) {\n            probeController?.abort();');
// Is a second presentation of the paused opening picture affecting the
// total? Change only the start of an already-authorized quarter-speed replay.
// Keep every counter, warning and acceptance rule identical in both arms.
if (fallbackOnly) {
    const skipped='skipped = missed || !!quality?.droppedVideoFrames;';
    once(skipped,skipped+`
            if (!err) window.passes.push({rate,retained:samples.length,skipped,
                total:quality?.totalVideoFrames,drops:quality?.droppedVideoFrames,
                lastPresented,callbackMisses,interrupted:samples.filter(s=>s.interrupted).length});`);
    if (immediate) {
        const settle='if (!remote && !startUs && durationUs <= 5000000 && video.paused) {';
        once(settle,settle.replace('video.paused','video.paused && rate!==.25'));
    }
}
const loaded='video.onloadedmetadata = () => {\n            try {\n                checkSize();';
once(loaded,loaded.replace('= ()','= async ()'));
const play='                try {\n                    if (startUs) video.currentTime';
once(play,`                if (!remote && !seek && !segment && !window.ordinary && !playbackOnly.get(signal)?.has(side)) {
                    const probe = new AbortController();
                    const local = AbortSignal.any([signal,probe.signal]);
                    probeController=probe;
                    const begin=performance.now();
                    const batch=await captureWindow(file,startUs,limitUs,ctx,local,{
                        fit:window.fit,progress:()=>{
                            if (window.inject && ++window.projected===3) throw Error('test projection');
                            if (!finished) expectProgress();
                        }
                    });
                    probeController=undefined;
                    if (performance.now()-begin>2500) window.slow=(window.slow||0)+1;

                    if (finished) return;
                    check(signal);
                    if (batch.kind==='direct') {
                        if (batch.samples.length>capacity) throw Error('capacity');
                        samples.push(...batch.samples);
                        window.stats.push({...batch.budget,peak:batch.peak,indexBytes:batch.indexBytes});
                        finish();
                        return;
                    }
                    window.stats.push({fallback:batch.reason});
                    if (!playbackOnly.has(signal)) playbackOnly.set(signal,new Set());
                    playbackOnly.get(signal).add(side);
                    finish(new RetryOrdinary());
                    return;
                }
`+play);
// In-memory challenge using actual pictures from the equal short windows.
// Vacate a block of correct rows. Keep the clocks but replace the block
// with a held picture or pictures from elsewhere on the same deck.
async function challenge(sequences,original,compare,bridge,signal) {
    const checks=[];
    for(const end of [80,96]) {
        const start=end-10;
        const base=original.slice(0,96).filter(row=>row.reference<start || row.reference>=end);
        for(const kind of ['same','hold','moved']) {
            const a=sequences[0].slice(0,96), b=sequences[1].slice(0,96);
            for (let i=start;i<end;i++) {
                const source=kind==='hold'?start-1:kind==='moved'?i+90:i;
                b[i]={...b[i],image:sequences[1][source].image};
            }
            let calls=0;
            const retry=async(...args)=>{calls++;return compare(...args);};
            const answer=await bridge([a,b],base,retry,signal);
            if (!base.every(row=>answer.includes(row))) throw Error('changed anchor');
            checks.push({hole:end===96?'tail':'interior',kind,calls,gained:answer.length-base.length});
        }
    }
    return checks;
}

const match='const pairs = reason ? [] : await compareWindows(sequences,starts,signal);';
once(match,`const original = reason ? [] : await compareWindows(sequences,starts,signal);
            const pairs = await bridgeWindows(sequences,original,compareWindows,signal);
            if(window.challenge) window.checks=await (${challenge.toString()})(sequences,original,compareWindows,bridgeWindows,signal);
            window.oldPairs=original.map(p=>[p.reference,p.candidate,p.distance]);
            const now=new Map(pairs.map(p=>[p.reference,p]));
            window.preserved=original.every(p=>now.get(p.reference)===p);`);
const summary='result = {...summarize(sequences, pairs),reason,starts,metadata};';
once(summary,summary+(fallbackOnly ?
    '\nwindow.sigs=sequences[0].map(({image})=>('+signature.toString()+')(image));' :
    '\n('+observe.toString()+')(sequences);'));
const csv=file=>readFileSync(file,'utf8').trimEnd().split(/\r?\n/).slice(1).map(l=>l.split(',').map(Number));

async function controls(p,file) {
    // The real deck clears its input on selection. Keep a private test
    // picker so these injected failures never change the player's decks.
    await p.evaluate(()=>{
        const input=document.createElement('input');
        input.type='file';input.id='probe-file';input.hidden=true;
        document.body.append(input);
    });
    await p.setInputFiles('#probe-file',file);
    const data=await p.evaluate(async()=>{
        const {captureWindow}=await import('./bounded.mjs');
        const input=document.querySelector('#probe-file');
        const source=input.files[0];input.remove();
        const counts={opened:0,closed:0};
        const Decoder=window.VideoDecoder;
        window.VideoDecoder=class extends Decoder {
            constructor(opts){super(opts);counts.opened++;}
            close(){super.close();counts.closed++;}
        };
        const run=async(mode,end=22500000)=>{
            const controller=new AbortController();
            let calls=0,bytes=0;
            const canvas=document.createElement('canvas');
            canvas.width=180;canvas.height=320;
            const ctx=canvas.getContext('2d',{willReadFrequently:true});
            const read=ctx.getImageData.bind(ctx);
            ctx.getImageData=(...args)=>{
                if (++calls===3) {
                    if (mode==='abort') controller.abort();
                    if (mode==='fail') throw Error('projection stopped');
                }
                return read(...args);
            };
            const file={size:source.size,slice:(a,b)=>{
                bytes+=b-a;
                return source.slice(a,b);
            }};
            const start=mode==='large'?0:18500000;
            try {
                const batch=await captureWindow(file,start,end,ctx,controller.signal);
                return {kind:batch.kind,phase:batch.phase,reason:batch.reason,
                    samples:batch.samples?.length??0,calls,bytes,...counts};
            } catch(error) {
                if(error.name!=='AbortError') throw error;
                return {kind:'aborted',calls,bytes,...counts};
            }
        };
        try {
            return [await run('large',24000000),await run('fail'),await run('abort')];
        } finally { window.VideoDecoder=Decoder; }
    });
    const [big,fail,cancel]=data;
    assert.equal(big.kind,'fallback');
    assert.equal(big.phase,'plan');
    assert.equal(big.reason,'preview bytes');
    assert.equal(big.samples+big.calls+big.opened,0);
    assert.equal(fail.kind,'fallback');
    assert.equal(fail.reason,'projection stopped');
    assert.equal(fail.samples,0);
    assert.equal(fail.calls,3);
    assert.equal(cancel.kind,'aborted');
    assert.equal(cancel.calls,3);
    assert.equal(cancel.opened,2);
    assert(data.every(item=>item.opened===item.closed));
    return data;
}

// The full files contain a leading hold. Measure every retained picture
// separately from the downstream windowed matcher. No order is assigned
// to copies of the repeated marker zero.
function oracle(file) {
    const meta=JSON.parse(execFileSync('ffprobe',['-v','error','-threads','1',
        '-select_streams','v:0','-show_entries','frame=best_effort_timestamp_time','-of','json',file]));
    const raw=execFileSync('ffmpeg',['-v','error','-nostdin','-threads','1','-i',file,'-an',
        '-vf','crop=264:28:0:0,scale=11:1:flags=area,format=gray','-threads','1',
        '-fps_mode','passthrough','-f','rawvideo','-']);
    assert.equal(raw.length,11*meta.frames.length);
    return meta.frames.map((entry,i)=>{
        let id=0;
        for(let bit=0;bit<11;bit++) if (raw[11*i+bit]>128) id |= 1<<bit;
        return [Math.round(+entry.best_effort_timestamp_time*1e6),id];
    });
}
async function fullFiles(p,click,done,text,path) {
    const original=oracle(path('A')),delayed=oracle(path('B'));
    assert.equal(original.length,1439);
    assert(original.every((r,i)=>r[1]===i));
    assert.equal(delayed.length,original.length+60);
    assert(delayed.every((r,i)=>r[1]===Math.max(0,i-60)));
    const runs=[];
    for (const reverse of [false,true]) {
        await click('clear');
        await p.evaluate(()=>{window.fit=true;window.ids=null;window.stats=[];window.slow=0;});
        await p.setInputFiles('#a',path(reverse?'B':'A'));
        await p.setInputFiles('#b',path(reverse?'A':'B'));
        await p.fill('#span','');
        await click('compare');await done();
        const {ids,stats,before,preserved,slow}=await p.evaluate(()=>({ids:window.ids,stats:window.stats,
            before:window.oldPairs,preserved:window.preserved,slow:window.slow}));
        assert(preserved);
        assert(ids,await text('status'));
        assert.equal(stats.length,2);
        const refs=reverse?[delayed,original]:[original,delayed];
        for(let i=0;i<2;i++) {
            const src=refs[i];
            assert(!stats[i].fallback,stats[i].fallback);
            assert.equal(ids[i].length,src.length);
            assert(stats[i].preview<=64*1024*1024);
            assert.equal(stats[i].preview,stats[i].width*stats[i].height*src.length*4);
            for(let k=0;k<src.length;k++) assert.deepEqual(ids[i][k],src[k], 'marker '+i+' / '+k);
        }
        const count=Number(await text('count'));
        const holes=[];
        let last=0;
        for(const [i,j] of [...before,[ids[0].length,ids[1].length]]) {
            if (last && i>last+1) holes.push([last+1,i-1]);
            last=i;
        }
        const prior=before.filter(([i,j])=>ids[0][i][1] && ids[0][i][1]===ids[1][j][1]).length;
        const run={reverse,stats,count,holes,prior,priorCount:before.length,correct:0,wrong:0,uncertain:0,slow};
        if (count) {
            const [download]=await Promise.all([p.waitForEvent('download'),click('download')]);
            const rows=csv(await download.path());
            assert.equal(rows.length,count);
            let prev=[0,0];
            const previous=new Map(before.map(([i,j,d])=>[i,[j,d]]));
            for (const [i,j,a,b,d,distance,,,wa,wb,,,seek,same,pa,pb] of rows) {
                assert.deepEqual([wa,wb,seek,same,pa,pb],[0,0,0,0,0,0]);
                if (previous.has(i-1)) {
                    assert.deepEqual(previous.get(i-1),[j-1,distance]);
                    previous.delete(i-1);
                }
                assert(i>prev[0] && j>prev[1]);
                prev=[i,j];
                const [ta,x]=ids[0][i-1], [tb,y]=ids[1][j-1];
                assert.deepEqual([a,b,d],[ta,tb,tb-ta]);
                if (x!==y) run.wrong++;
                else if (!x) run.uncertain++;
                else run.correct++;
            }
            assert.equal(previous.size,0);
        }
        run.missed=original.length-1-run.correct;
        assert.equal(run.wrong,0);
        assert.equal(run.uncertain,0);
        assert.equal(run.prior,run.priorCount);
        run.gained=run.correct-prior;
        run.lost=0;
        assert.equal(run.missed,0);
        runs.push(run);
    }
    return runs;
}

// Trigger the real unsupported-track path or abandon two already painted
// pictures on a forced third-frame failure. Check the ordinary replay against
// the exact same bytes on a separate, fresh capture. No CSV columns ignored.
async function fallbacks({p,fixture,click,text,done},engine) {
    const source=fixture('ordinary.mp4'), multi=fixture('two-tracks.mp4');
    const generate=(file,...args)=>execFileSync('ffmpeg',['-nostdin','-loglevel','error','-n',
        ...args,'-movflags','+faststart',file]);
    generate(source,'-f','lavfi','-i','testsrc2=size=192x108:rate=16','-frames:v','32','-an',
        '-c:v','libx264','-threads','1','-g','16','-bf','2','-sc_threshold','0');
    generate(multi,'-i',source,'-map','0:v','-map','0:v','-c','copy');
    const expected=JSON.parse(execFileSync('ffprobe',['-loglevel','error','-select_streams','v:0',
        '-show_entries','frame=pts_time','-of','json',source])).frames.map(f=>Math.round(+f.pts_time*1e6));
    assert.equal(expected.length,32);
    const runs=[];
    for(const [file,trigger] of [[multi,'video tracks'],[source,'test projection']]) {
        const pair=[];
        for(const ordinary of [true,false]) {
            if(await p.isEnabled('#clear')) await click('clear');
            for (const side of ['a','b']) await p.setInputFiles('#'+side,file);
            await p.evaluate(({ordinary,trigger})=>{
                window.passes=[];window.stats=[];window.sigs=null;window.ordinary=ordinary;window.projected=0;
                window.inject=!ordinary && trigger==='test projection';
            },{ordinary,trigger});
            await click('compare');await done();
            const {sigs,stats,projected,passes}=await p.evaluate(()=>({sigs:window.sigs,passes:window.passes,
                stats:window.stats,projected:window.projected}));
            assert(sigs,await text('status'));
            assert.deepEqual(stats,ordinary?[]:[{fallback:trigger}]);
            assert.equal(projected,!ordinary && file===source?3:0);
            const {ids}=identify(source,sigs,{webkitPlayback:engine==='webkit' && process.platform==='darwin'});
            assert.deepEqual(ids,expected.map((_,i)=>i));
            const [download]=await Promise.all([p.waitForEvent('download'),click('download')]);
            const path=await download.path();
            const rows=csv(path);
            assert.deepEqual(rows.map(row=>row.slice(0,5)),expected.map((t,i)=>[i+1,i+1,t,t,0]));
            pair.push({ordinary,projected,passes,correct:ids.length,sha256:createHash('sha256')
                .update(readFileSync(path)).digest('hex'),warnings:rows.map(row=>row.slice(8,10))
                .filter(([a,b])=>a||b).length});
        }
        runs.push({trigger,pair,equal:pair[0].sha256===pair[1].sha256});
    }
    return runs;
}

require(join(ui,'browser.cjs'))(async({p,fixture,click,done,text,requests})=>{
    const kit=fixture('numbered');
    if (!fallbackOnly) execFileSync('sh',[generator,kit]);
    const path=id=>join(kit,id+'.mp4');
    const base=new URL('./',p.url()).href;
    for(const name of ['clock.mjs','bounded.mjs','bridge.mjs']) {
        await p.route(base+name,route=>route.fulfill({path:join(__dirname,name),contentType:'text/javascript'}));
    }
    await p.route(base+'bench.js?*',r=>r.fulfill({contentType:'text/javascript',
        body:"import {bridgeWindows} from './bridge.mjs';\nimport {captureWindow} from './bounded.mjs';\n"+js}));
    await p.reload();await done();
    const browser=p.context().browser();
    if (fallbackOnly) {
        const engine=browser.browserType().name();
        const runs=await fallbacks({p,fixture,click,text,done},engine);
        assert.deepEqual(requests,[]);
        console.log(JSON.stringify({engine,version:browser.version(),immediate,runs}));
        assert(runs.every(r=>r.equal),'ordinary and fallback CSV differ');
        return;
    }
    const full=csv(join(kit,'expected-B.csv')), cut=csv(join(kit,'expected-cut.csv'));
    assert.equal(full.length,240);
    assert.equal(cut.length,228);
    const report={engine:browser.browserType().name(),version:browser.version(),
        controls:await controls(p,path('A')),sources:{},cases:[]};
    const timeline={
        A:full.map(([a,,,id])=>[a,id]),
        B:full.map(([,b,,id])=>[b,id]),
        cut:cut.map(([,b,,id])=>[b,id])
    };
    const starts={A:'18.500',B:'19.501',cut:'0',other:'0'};
    for(const [other,expected] of [['B',full],['cut',cut],['other',[]]]) {
        let forward;
        for(const reverse of [false,true]) {
            if(await p.isEnabled('#clear')) await click('clear');
            await p.evaluate(enabled=>{
                window.ids=null;window.stats=[];window.challenge=enabled;window.checks=null;
            },other==='B');
            const names=reverse?[other,'A']:['A',other];
            for(const [i,name] of names.entries()) {
                const deck=i?'b':'a';
                await p.setInputFiles('#'+deck,path(name));
                await p.fill('#start-'+deck,starts[name]);
            }
            await p.fill('#span','4');
            await click('compare');await done();
            const {ids,stats,before,preserved,checks}=await p.evaluate(()=>({ids:window.ids,stats:window.stats,
                before:window.oldPairs,preserved:window.preserved,checks:window.checks}));
            assert(preserved);
            assert.equal(before.length,expected.length);
            if(other==='B') {
                assert.equal(checks.length,6);
                for(const item of checks) {
                    assert(item.calls>0);
                    assert.equal(item.gained,item.kind==='same'?10:0,JSON.stringify(item));
                }
                (report.challenges??=[]).push({reverse,checks});
            }
            assert(ids,await text('status'));
            assert.equal(stats.length,2);
            for(const [i,name] of names.entries()) {
                assert(!stats[i].fallback,stats[i].fallback);
                if(timeline[name]) assert.deepEqual(ids[i],timeline[name]);
                else assert.equal(ids[i].length,240);
                const {peak,...fixed}=stats[i];
                if(report.sources[name]) assert.deepEqual(report.sources[name],fixed);
                report.sources[name]=fixed;
                report.peak=Math.max(peak,report.peak||0);
            }
            assert.equal(Number(await text('count')),expected.length);
            if (expected.length) {
                const [download]=await Promise.all([p.waitForEvent('download'),click('download')]);
                const rows=csv(await download.path());
                assert.equal(rows.length,expected.length);
                const pairs=rows.map(([i,j,a,b,d,distance,,,wa,wb,,,seek,same,pa,pb],k)=>{
                    const [left,right,offset,id]=expected[k];
                    assert.deepEqual([a,b,d],reverse?[right,left,-offset]:[left,right,offset]);
                    assert.deepEqual(ids[0][i-1],[a,id]);
                    assert.deepEqual(ids[1][j-1],[b,id]);
                    assert.deepEqual([wa,wb,seek,same,pa,pb],[0,0,0,0,0,0]);
                    return reverse?[j,i,distance]:[i,j,distance];
                });
                if(reverse) assert.deepEqual(pairs,forward);
                else forward=pairs;
            } else {
                assert.equal(await text('quality'),'—');
                assert(await p.isDisabled('#download'));
            }
            report.cases.push({order:names,exact:expected.length,wrong:0,missing:0});
        }
    }
    assert.equal(report.controls[0].bytes,report.sources.A.indexBytes);
    report.full=await fullFiles(p,click,done,text,path);
    assert.deepEqual(requests,[]);
    console.log(JSON.stringify(report));
});
