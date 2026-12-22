// SPDX-License-Identifier: LGPL-2.1-or-later
// Generated AVC only. All browser requests are served locally or rejected.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync: exec} = require('node:child_process');
const {createHash} = require('node:crypto');
const {chromium, webkit, firefox} = require('playwright');
const engines = {chromium, webkit, firefox};
const moduleBytes = fs.readFileSync(process.argv[2] || path.join(__dirname, 'clock.mjs'));
const origin = 'https://seek.invalid/';

function generate(file) {
    const filters = ['drawbox=x=0:y=0:w=192:h=16:color=black:t=fill'];
    for (let i=0; i<12; i++) filters.push("drawbox=x="+(16*i)+":y=0:w=16:h=16:color=white:t=fill:enable='eq(mod(trunc(n/"+(1<<i)+"),2),1)'");
    exec('ffmpeg',['-nostdin','-v','error','-n','-f','lavfi','-i','testsrc2=size=192x112:rate=30:duration=130',
        '-vf',filters.join(','),'-c:v','libx264','-threads','2','-preset','veryfast','-pix_fmt','yuv420p','-g','480',
        '-sc_threshold','0','-bf','3','-movflags','+faststart',file]);
}

async function exercise() {
    const file=document.querySelector('input').files[0];
    const {readTrack, decodeWindow, paint}=await import('./clock.mjs');
    const track=await readTrack(file), native=window.VideoDecoder;
    const canvas=document.createElement('canvas');
    canvas.width=192;canvas.height=112;
    const ctx=canvas.getContext('2d',{alpha:false,willReadFrequently:true});
    const all=[], retries=[];
    let current, active=0;
    // Keep the native decoder and its asynchronous callbacks. Count JS-visible
    // lifetimes. One case requests cancellation immediately after a real flush.
    window.VideoDecoder=class {
        constructor(options) {
            const s=current;
            const decoder=this.decoder=new native({
                error:options.error,
                output(frame) {
                    if (s.settled) s.late++;
                    s.outputs++;
                    try { options.output(frame); }
                    finally { if(frame.codedWidth===0) s.framesClosed++; }
                },
            });
            s.created++;active++;
            this.stats=s;
        }
        get state(){return this.decoder.state;}
        configure(config){this.decoder.configure(config);}
        decode(packet){this.stats.issued++;this.decoder.decode(packet);}
        flush(){
            const work=this.decoder.flush(),s=this.stats;
            if(s.mode==='flush')s.cancel();
            if(s.mode==='flush-wait')return s.hold(work);
            return work;
        }
        close(){
            this.decoder.close();
            if(this.decoder.state==='closed'){this.stats.closed++;active--;}
        }
    };
    async function trial(mode) {
        const ac=new AbortController();
        const reason=new DOMException('Cancelled test','AbortError');
        const failure=new Error('Project test');
        const s=current={mode,created:0,closed:0,reads:0,issued:0,outputs:0,framesClosed:0,projects:0,late:0,afterAbort:0};
        s.cancel=()=>ac.abort(reason);
        // Withhold a real read or flush completion until the caller has
        // unwound. The watchdog releases it only to expose a deadlock.
        let release,watchdog;
        s.hold=work=>{
            const pending=new Promise(resolve=>{
                // Observe a rejection immediately, even if close rejects flush.
                work.catch(()=>{});
                release=()=>resolve(work);
                watchdog=setTimeout(()=>{s.watchdog=true;release();},2000);
            });
            s.held=true;
            queueMicrotask(s.cancel);
            return pending;
        };
        // Interpose only on the timing of an ordinary read. Keep bytes intact.
        const blob={size:file.size,slice(begin,end){
            return {async arrayBuffer(){
                const pending=file.slice(begin,end).arrayBuffer();
                s.reads++;
                if(s.reads===310 && mode==='preroll')s.cancel();
                if((s.reads===310 && mode==='packet-wait') ||
                   (s.reads===1 && mode==='index-wait'))return s.hold(pending);
                return pending;
            }};
        }};
        function project(frame) {
            if(ac.signal.aborted)s.afterAbort++;
            s.projects++;
            if(mode==='output' && s.projects===37)s.cancel();
            if(mode==='error' && s.projects===19)throw failure;
            if(mode!=='retry')return frame.timestamp;
            paint(ctx,frame,track.turn);
            const data=ctx.getImageData(0,8,192,1).data;
            let id=0;
            for(let i=0;i<12;i++) if(data[(16*i+8)*4]>128)id|=1<<i;
            return [frame.timestamp,id];
        }
        try {
            if(mode==='index-wait') {
                await readTrack(blob,ac.signal);
                throw Error('cancelled index returned a track');
            }
            const out=await decodeWindow(blob,track,125000000,128000000,project,ac.signal);
            s.status='success';s.peak=out.peak;
            retries.push(out.result);
        } catch(e) {
            if(e!==reason && e!==failure)throw e;
            s.status=e===reason?'cancelled':'project error';
        }
        s.active=active;
        s.settled=true;
        if(release) {
            clearTimeout(watchdog);
            s.beforeRelease=!s.watchdog;
            release();
        }
        delete s.hold;
        delete s.cancel;
        all.push(s);
    }
    try {
        for(const mode of ['preroll','output','flush','error','index-wait','packet-wait','flush-wait']) {
            await trial(mode);
            await trial('retry');
        }
        return {all,retries};
    } finally {window.VideoDecoder=native;}
}

async function run(name,file) {
    const browser=await engines[name].launch(name==='chromium'?{executablePath:process.env.CHROME_PATH||undefined,
        args:['--disable-background-networking','--disable-extensions','--mute-audio','--host-resolver-rules=MAP * ~NOTFOUND']}:{});
    try {
        const page=await browser.newPage({serviceWorkers:'block'});
        const errors=[];
        page.on('pageerror',e=>errors.push(e.message));
        await page.route('**/*',route=>{
            const req=route.request();
            if(req.method()==='GET'&&!req.postData()){
                if(req.url()===origin)return route.fulfill({contentType:'text/html',body:'<input type=file>'});
                if(req.url()===origin+'clock.mjs')return route.fulfill({contentType:'text/javascript',body:moduleBytes});
            }
            errors.push('unexpected request');return route.abort();
        });
        await page.goto(origin);
        await page.locator('input').setInputFiles(file);
        const {all,retries}=await page.evaluate(exercise);
        assert.deepEqual(errors,[]);
        assert.equal(all.length,14);
        assert.equal(retries.length,7);
        for(const s of all) {
            assert.equal(s.created,s.mode==='index-wait'?0:1);
            assert.equal(s.closed,s.created);
            if(s.mode.endsWith('-wait')) {
                assert.equal(s.held,true);
                assert.equal(s.beforeRelease,true,s.mode+' waited for completion');
            }
            assert.equal(s.active,0);
            assert.equal(s.afterAbort,0);
            assert.equal(s.late,0);
            assert.equal(s.framesClosed,s.outputs);
            if(s.mode==='retry'){
                assert.equal(s.status,'success');
                assert(s.peak<=24 && s.outputs===s.issued);
                assert.equal(s.projects,90);
            } else if(s.mode==='error'){
                assert.equal(s.status,'project error');assert.equal(s.projects,19);
            } else {
                assert.equal(s.status,'cancelled');
                if(s.mode==='preroll'||s.mode==='packet-wait'){assert.equal(s.issued,309);assert.equal(s.projects,0);}
                if(s.mode==='output')assert.equal(s.projects,37);
            }
        }
        // Compare only after decode. The browser got no oracle positions or times.
        const packets=JSON.parse(exec('ffprobe',['-v','error','-select_streams','v:0','-show_entries',
            'packet=pts_time,flags','-of','json',file])).packets;
        assert.equal(packets.length,3900);
        const times=packets.map(({pts_time})=>Math.round(pts_time*1e6));
        assert(times.some((v,i)=>i>0 && v<times[i-1]));
        const expected=times.sort((a,b)=>a-b).map((v,i)=>[v,i]).filter(([v])=>v>=125000000&&v<128000000);
        assert.equal(expected.length,90);
        for(const r of retries)assert.deepEqual(r,expected);
        console.error(name, browser.version(), 'PASS', all.map(s=>s.mode+' '+s.outputs+'/'+s.framesClosed).join(', '));
        return {name,version:browser.version(),all};
    } finally {await browser.close();}
}
async function main(){
    const folder=fs.mkdtempSync(path.resolve('seek-cancel-'));
    try {
        const file=path.join(folder,'long.mp4');
        generate(file);
        const results={sha256:createHash('sha256').update(moduleBytes).digest('hex'),browsers:[]};
        for(const name of process.argv.length>3?process.argv.slice(3):Object.keys(engines))
            results.browsers.push(await run(name,file));
        console.log(JSON.stringify(results,null,2));
    } finally {fs.rmSync(folder,{recursive:true,force:true});}
}
main().catch(e=>{console.error(e); process.exitCode=1;});
