// SPDX-License-Identifier: LGPL-2.1-or-later
// Lifecycle and output contracts for the generated fixture reader only.
import test from 'node:test';
import assert from 'node:assert/strict';
import {decodeWindow,readTrack} from './clock.mjs';

function env(t) {
    const stats={opened:0,closed:0,frames:0,released:0,projects:[],issued:0};
    const timers=new Map();
    const config={codedWidth:270,codedHeight:480};
    const rows=Array.from({length:3},(_,i)=>({us:i*1000,key:!i,size:1,offset:i}));
    const file=new Blob([new Uint8Array(3)]);
    const ctrl={stats,config,rows,file,timers};
    class Decoder {
        constructor(callbacks){this.callbacks=callbacks;ctrl.decoder=this;stats.opened++;}
        configure(){this.state='configured';}
        decode(chunk) {
            stats.issued++;
            if(ctrl.decode) return ctrl.decode(this,chunk);
            this.send(chunk.timestamp);
        }
        send(timestamp,overrides={}) {
            stats.frames++;
            let released=false;
            this.callbacks.output({timestamp,codedWidth:272,codedHeight:480,
                visibleRect:{x:0,y:0,width:270,height:480},displayWidth:270,displayHeight:480,
                ...overrides,close(){assert(!released);released=true;stats.released++;}});
        }
        async flush(){return ctrl.flush?.();}
        close(){assert.notEqual(this.state,'closed');this.state='closed';stats.closed++;}
    }
    const globals={VideoDecoder:Decoder,EncodedVideoChunk:class {
        constructor({timestamp}){this.timestamp=timestamp;}
    },setTimeout(fn,ms,...args){
        const id={};
        timers.set(id,()=>fn(...args));
        return id;
    },clearTimeout(id){timers.delete(id);}};
    for(const [key,value] of Object.entries(globals)) {
        const old=Object.getOwnPropertyDescriptor(globalThis,key);
        t.after(()=>{if(old) Object.defineProperty(globalThis,key,old); else delete globalThis[key];});
        Object.defineProperty(globalThis,key,{value,configurable:true});
    }
    ctrl.run=(bytes=file,signal,start=0)=>decodeWindow(bytes,{rows,config},start,3000,frame=>{
        stats.projects.push(frame.timestamp);return frame.timestamp;
    },signal);
    ctrl.check=()=>{
        assert.equal(stats.opened,stats.closed);
        assert.equal(stats.frames,stats.released);
        assert.equal(timers.size,0);
    };
    return ctrl;
}
function gate() {
    const entered=Promise.withResolvers(),paused=Promise.withResolvers();
    const wait=()=>{entered.resolve();return paused.promise;};
    return {entered:entered.promise,wait,release:paused.resolve,reject:paused.reject};
}

for(const phase of ['index','packet','flush','queue']) for(const reason of ['cancel','timeout']){
    test(reason+' during '+phase+' does not wait for the resource',async t=>{
        const c=env(t),g=gate(),ac=new AbortController(),err=new Error('cancel');
        const blocked={size:8,slice:()=>({arrayBuffer:g.wait})};
        if(phase==='queue') {
            c.rows.splice(0,3,...Array.from({length:26},(_,i)=>({us:i,key:!i,size:1,offset:0})));
            c.decode=()=>{if(c.stats.issued===24) g.wait();};
        }
        if(phase==='flush') c.flush=g.wait;
        const pending=phase==='index'?readTrack(blocked,ac.signal):
            c.run(phase==='packet'?blocked:c.file,ac.signal);
        await g.entered;
        if(reason==='cancel') ac.abort(err);
        else for(const fire of c.timers.values()) fire();
        const outcome=await Promise.race([pending.then(()=>null,e=>e),new Promise(r=>setImmediate(()=>r('still waiting')))]);
        assert.notEqual(outcome,'still waiting');
        if(reason==='cancel')assert.equal(outcome,err);
        else assert.match(outcome.message,/timeout/);
        if(phase==='queue') assert.equal(c.stats.issued,24);
        if(phase==='packet')assert.equal(c.stats.issued,0);
        c.check();
        c.stats.projects.length=0;
        c.rows.splice(0,c.rows.length,...[0,1,2].map(i=>({us:1000*i,key:!i,size:1,offset:i})));
        delete c.flush;delete c.decode;
        const prior=c.decoder;
        const retry=c.run();
        if(phase==='flush')g.reject(new Error('old flush'));
        else g.release(new ArrayBuffer(1));
        prior?.send(0);
        assert.deepEqual((await retry).result,[0,1000,2000]);
        assert.deepEqual(c.stats.projects,[0,1000,2000]);
        c.check();
    });
}

test('asynchronous decoder error during a pending packet read',async t=>{
    const c=env(t),g=gate(),failure=Error('decoder failed');
    const pending=c.run({slice:()=>({arrayBuffer:g.wait})});
    await g.entered;
    c.decoder.callbacks.error(failure);
    const outcome=await Promise.race([pending.catch(e=>e),new Promise(r=>setImmediate(()=>r('still waiting')))]);
    assert.equal(outcome,failure);
    g.reject(Error('late read error'));
    c.check();
    assert.deepEqual(c.stats.projects,[]);
});

for (const [why,change] of [
    ['excessive coded surface',{codedWidth:4096}],
    ['invalid crop',{visibleRect:{x:3,y:0,width:270,height:480}}],
    ['substituted picture size',{visibleRect:{x:0,y:0,width:268,height:480}}],
    ['display size changed',{displayHeight:481}],
    ['non-integral surface',{codedHeight:480.5}],
    ['unissued output time',{timestamp:17000}]
]) test('reject '+why+' in preroll before projection',async t=>{
    const c=env(t);
    c.decode=(d,p)=>d.send(p.timestamp,p.timestamp?{}:change);
    await assert.rejects(c.run(c.file,undefined,1000),/decoded (geometry|timestamp)/);
    assert.deepEqual(c.stats.projects,[]);
    c.check();
});

test('duplicate outside the window cannot hide an omitted preroll output',async t=>{
    const c=env(t);
    c.decode=(d,p)=>d.send(p.timestamp===1000?0:p.timestamp);
    await assert.rejects(c.run(c.file,undefined,2000),/decoded timestamp/);
    assert.deepEqual(c.stats.projects,[]);
    c.check();
});

test('padded surfaces and reordered, issued pictures retain their exact presentation times',async t=>{
    const c=env(t);
    [c.rows[1].us,c.rows[2].us]=[c.rows[2].us,c.rows[1].us];
    c.decode=(d,p)=>{if(!p.timestamp)d.send(0);else if(p.timestamp===1000){d.send(1000);d.send(2000);}};
    assert.deepEqual((await c.run()).result,[0,1000,2000]);
    c.check();
});
