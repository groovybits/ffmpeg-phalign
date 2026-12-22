// SPDX-License-Identifier: LGPL-2.1-or-later
// Offline, generated test data only. FFprobe is a separate output oracle.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync:exec}=require('node:child_process');
const {createHash}=require('node:crypto');
const {chromium,firefox,webkit}=require('playwright');
const bench=process.argv[2];
const browsers={chromium,webkit,firefox};
const origin='https://clock.invalid/';
function generate(dir) {
    const clips=[];
    function make(name,options) {
        const file=path.join(dir,name);
        exec('ffmpeg',['-nostdin','-v','error','-n',...options,file]);
        return file;
    }
    const stamps=['drawbox=x=0:y=0:w=320:h=16:color=black:t=fill'];
    for(let i=0;i<10;i++) stamps.push("drawbox=x="+32*i+":y=0:w=32:h=16:color=white:t=fill:enable='eq(mod(trunc(n/"+(1<<i)+"),2),1)'");
    const avc=['-c:v','libx264','-threads','2','-pix_fmt','yuv420p'];
    const pattern=(rate,size='360x640')=>['-f','lavfi','-i','testsrc2=size='+size+':rate='+rate];
    const sound=hz=>['-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000'];
    for(const [name,rate,n,vfr] of [['full.mov','30',720,false],['rate.mp4','60000/1001',720,false],['variable.mp4','24',240,true]]) {
        const audio=name!=='full.mov';
        const filters=vfr?[...stamps,'setpts=PTS+floor(N/6)']:stamps;
        const file=make(name,[...pattern(rate),...(audio?sound(480):[]),'-vf',filters.join(','),'-frames:v',String(n),
            '-fps_mode','vfr',...avc,'-preset','veryfast','-g','60','-bf','3',
            ...(audio?['-c:a','aac']:['-movflags','+faststart'])]);
        clips.push({file,n,vfr,numbered:true});
    }
    for(const degrees of [90,180,270]) {
        const file=make('turn'+degrees+'.mp4',['-display_rotation:v:0',String(degrees),'-i',clips[0].file,
            '-frames:v','60','-c','copy']);
        clips.push({file,n:60,numbered:true,turn:degrees/90});
    }
    // Same original pictures and edit as the 24 fps paired playback control.
    const a=make('original.mp4',[...pattern(24,'640x360'),'-frames:v','48',...avc,'-crf','13']);
    const b=make('edited.mp4',['-i',a,'-vf',"select='not(eq(n,15))',setpts=N/(24*TB)",...avc,'-crf','21']);
    for(const [name,file,n,hz] of [['a.mp4',a,48,530],['b.mp4',b,47,680]]) {
        clips.push({file:make(name,['-i',file,...sound(hz),'-t',n===48?'2':'1.958','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac']),n,numbered:false});
    }
    const invalid=[
        make('fragment.mp4',['-i',a,'-c','copy','-movflags','+frag_keyframe+empty_moov']),
        make('rotation.mp4',['-display_rotation:v:0','45','-i',a,'-c','copy']),
        make('delay.mp4',['-itsoffset','0.25','-i',a,'-c','copy']),
    ];
    return {clips,invalid};
}
function oracle({file,n,vfr}) {
    const {packets:rows,streams}=JSON.parse(exec('ffprobe',['-v','error','-select_streams','v:0','-show_packets','-show_streams',
        '-show_entries','packet=pts,dts,pos,size,flags:stream=time_base','-of','json',file]));
    const base=streams[0].time_base.split('/').map(Number);
    assert.equal(rows.length,n);
    assert(rows.some(({pts,dts})=>pts!==dts));
    const pts=rows.map(r=>r.pts).sort((a,b)=>a-b);
    if(vfr) assert(new Set(pts.slice(1).map((x,i)=>x-pts[i])).size>1);
    return rows.map(({pts,pos,size,flags})=>[Math.round(pts*base[0]*1e6/base[1]),+pos,+size,flags.includes('K')]);
}

// Reuse the exact Beta 6 area-weighted thumbnail packer in the test page.
// Import no UI or player state. Reject other source versions.
function packer() {
    const source=fs.readFileSync(path.join(bench,'lab/videobench/bench.js'),'utf8');
    assert.equal(createHash('sha256').update(source).digest('hex'),
        'f39cdb342afa46b9b7a583e415436f73ae226a19527759d15b5d314fcfbf4e24');
    const i=source.indexOf('function weights(size)'), j=source.indexOf('// Own the middle',i);
    assert(i>0 && j>i);
    return "import {thumbnail} from './framealign.js';\n"+source.slice(i,j)+"\nexport {packed};";
}

// Independent orientation check. Sample the bright bars after FFmpeg autorotation.
function oriented(clip) {
    const y=exec('ffmpeg',['-v','error','-nostdin','-i',clip.file,'-vf','extractplanes=y',
        '-f','rawvideo','-pix_fmt','gray','pipe:1'],{maxBuffer:16*1024*1024});
    assert.equal(y.length,360*640*clip.n);
    const width=clip.turn%2?640:360;
    let out=[];
    for(let i=0;i<clip.n;i++) {
        let id=0;
        for(let bit=0;bit<10;bit++) {
            const x=16+32*bit;
            const [u,v]=[null,[8,360-x],[360-x,640-8],[640-8,x]][clip.turn];
            if(y[i*360*640+width*v+u]>128) id|=1<<bit;
        }
        assert.equal(id,i);
        out.push(id);
    }
    return out;
}

async function test(kind,fixtures) {
    const browser=await browsers[kind].launch(kind==='chromium'?{executablePath:process.env.CHROME_PATH||undefined,args:['--disable-background-networking','--disable-extensions','--mute-audio']}:{});
    try {
        const page=await browser.newPage({serviceWorkers:'block'});
        const engine=path.join(bench,'lab','videobench','engine');
        const files=new Map(['framealign.js','worker.js','framealign.wasm'].map(name=>[origin+name,path.join(engine,name)]));
        files.set(origin+'clock.mjs',path.join(__dirname,'clock.mjs'));
        const errors=[],pack=packer();
        page.on('pageerror',e=>errors.push(e.message));
        await page.route('**/*',route=>{
            const r=route.request(),url=r.url().split('?')[0];
            if(r.method()==='GET' && !r.postData()) {
                if(url===origin) return route.fulfill({contentType:'text/html',body:'<input type=file multiple>'});
                if(url===origin+'packed.js') return route.fulfill({contentType:'text/javascript',body:pack});
                if(files.has(url)) return route.fulfill({path:files.get(url),contentType:url.endsWith('.wasm')?'application/wasm':'text/javascript'});
            }
            errors.push('unrecognized request');return route.abort();
        });
        await page.goto(origin);
        const input=page.locator('input');
        const stats={engine:kind,version:browser.version(),clips:[]};
        for(const clip of fixtures.clips) {
            await input.setInputFiles(clip.file);
            const result=await page.evaluate(async numbered=>{
                const file=document.querySelector('input').files[0];
                const {readTrack,decodeWindow,paint}=await import('./clock.mjs');
                const {packed}=await import('./packed.js');
                const track=await readTrack(file);
                const canvas=document.createElement('canvas');
                const {turn}=track;
                canvas.width=numbered?(turn%2?640:360):320;
                canvas.height=numbered?(turn%2?360:640):180;
                const ctx=canvas.getContext('2d',{alpha:false,willReadFrequently:true});
                function project(frame) {
                    paint(ctx,frame,turn);
                    if(numbered) {
                        const stripe=turn%2
                            ?ctx.getImageData(turn===1?8:632,0,1,360).data
                            :ctx.getImageData(0,turn===2?632:8,360,1).data;
                        let id=0;
                        for(let i=0;i<10;i++) {
                            const x=16+32*i;
                            if(stripe[(turn===1||turn===2?360-x:x)*4]>128) id|=1<<i;
                        }
                        return [frame.timestamp,id];
                    }
                    return packed([{timeUs:frame.timestamp,image:ctx.getImageData(0,0,320,180)}],0)[0];
                }
                const decoded=[];
                const ranges=turn?[[0,3000000]]:numbered?[[0,60000000],[0,4000000],[8500000,11000000]]:[[0,3000000]];
                for (const [start,end] of ranges) {
                    const {result,...info}=await decodeWindow(file,track,start,end,project);
                    if (!numbered) (window.pictures??=[]).push(result);
                    decoded.push({start,end,...info,items:numbered?result:result.map(x=>x.timeUs)});
                }
                const map=track.rows.map(r=>[r.us,r.offset,r.size,!!r.key]);
                return {map,decoded,turn,indexBytes:track.indexBytes};
            },clip.numbered);
            // Packet data never enters the browser. Check the returned index after decoding.
            const reference=oracle(clip);
            assert.deepEqual(result.map,reference);
            assert.equal(result.turn,clip.turn||0);
            if(clip.turn) assert.deepEqual(result.decoded[0].items.map(r=>r[1]),oriented(clip));
            const timeline=reference.map(r=>r[0]).sort((a,b)=>a-b);
            const windows=[];
            for(const {items,...record} of result.decoded) {
                const keep=us=>us>=record.start && us<record.end;
                const expected=timeline.map((us,id)=>[us,id]).filter(([us])=>keep(us));
                assert.deepEqual(items,clip.numbered?expected:expected.map(r=>r[0]));
                assert(record.peak<=24 && record.issued===record.closed);
                if(record.start) {
                    assert(record.first>0 && reference[record.first][3]);
                    assert(record.issued<clip.n/2);
                }
                windows.push({...record,count:items.length});
            }
            stats.clips.push({name:path.basename(clip.file),packets:reference.length,indexBytes:result.indexBytes,windows});
            console.error(kind,path.basename(clip.file),windows.map(w=>w.count).join('/'));
        }
        const pairs=await page.evaluate(async()=>{
            const {align}=await import('./framealign.js');
            const [a,b]=window.pictures;
            const pairs=async(x,y)=>(await align(x,y)).map(({reference,candidate,distance})=>[reference,candidate,distance]);
            return [await pairs(a,b),await pairs(b,a)];
        });
        const expected=Array.from({length:47},(_,i)=>[i+(i>=15?1:0),i]);
        assert.deepEqual(pairs[0].map(p=>p.slice(0,2)),expected);
        assert.deepEqual(pairs[1].map(([b,a,d])=>[a,b,d]),pairs[0]);
        stats.edit={forward:pairs[0].length,reverse:pairs[1].length,wrong:0,missing:0};
        await input.setInputFiles([...fixtures.invalid,fixtures.clips[0].file]);
        stats.controls=await page.evaluate(async()=>{
            const {readTrack,decodeWindow}=await import('./clock.mjs');
            const files=[...document.querySelector('input').files],file=files.pop();
            const invalid=[];
            for(const blob of [...files,file.slice(0,7),file.slice(0,file.size-8)]) {
                try { await readTrack(blob);invalid.push('accepted'); }catch(e) { invalid.push(e.message); }
            }
            const track=await readTrack(file);
            const c=new AbortController();
            let cancelled=false,count=0;
            try {
                await decodeWindow(file,track,0,4000000,()=>{if(++count===3)c.abort();},c.signal);
            } catch(e) {cancelled=e.name==='AbortError';}
            const retry=await decodeWindow(file,track,8500000,11000000,frame=>frame.timestamp);
            return {invalid,cancelled,count,retry:retry.result.length};
        });
        assert.deepEqual(stats.controls.invalid,['fragment','display transform','edit list','short box','box bounds']);
        assert(stats.controls.cancelled && stats.controls.count===3 && stats.controls.retry===75);
        assert.deepEqual(errors,[]);
        return stats;
    } finally { await browser.close(); }
}
async function main() {
    assert(bench,'pass the extracted VideoBench Beta 6 folder');
    const engines=process.argv.length>3?process.argv.slice(3):Object.keys(browsers);
    assert(engines.every(k=>Object.hasOwn(browsers,k)));
    const dir=fs.mkdtempSync(path.join(os.tmpdir(),'clock-check-'));
    try {
        const fixtures=generate(dir);
        const results={ffmpeg:exec('ffmpeg',['-version'],{encoding:'utf8'}).split(' ')[2],
            wasm:createHash('sha256').update(fs.readFileSync(path.join(bench,'lab/videobench/engine/framealign.wasm'))).digest('hex'),browsers:[]};
        if(process.env.NATIVE_BUILD) {
            results.native=JSON.parse(exec('python3',['-IB',path.join(__dirname,'native.py'),
                process.env.NATIVE_BUILD,...fixtures.clips.slice(-2).map(c=>c.file)]));
        }
        for(const name of engines) results.browsers.push(await test(name,fixtures));
        console.log(JSON.stringify(results,null,2));
    } finally {fs.rmSync(dir,{recursive:true,force:true});}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
