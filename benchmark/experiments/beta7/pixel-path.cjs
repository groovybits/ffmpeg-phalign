// SPDX-License-Identifier: LGPL-2.1-or-later
// Compare the same generated pictures and microsecond clocks at the 32x32 API.
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const fs=require('node:fs'), path=require('node:path'), os=require('node:os');
const {width,height,groups,sample}=require('./first-media.cjs');
const [player,build,driver,trace,expected]=process.argv.slice(2);
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
function load(file,hash){
    const bytes=fs.readFileSync(path.join(player,'lab/videobench',file));
    assert.equal(sha(bytes),hash);
    return bytes;
}
const bench=load('bench.js','13d2398f1532a70b07d00ac43a22d7fdf63432e03567261715e06c7af6c47515').toString();
const js=load('engine/framealign.js','cc273e6edeacd445dca8df26436c853065f4ec13dd9c38b667be7428b80f8937').toString();
const wasm=load('engine/framealign.wasm','b938323401887b262203a7873c5b95426d20e5434db830d8a1988fdc98535271');
const api=new WebAssembly.Instance(new WebAssembly.Module(wasm),{}).exports;
// Only evaluate the three pure packing functions in the pinned sources.
const packed=new Function(js.slice(js.indexOf('const PIXELS'),js.indexOf('// Activity is')).replace(
    'export function thumbnail','function thumbnail')+
    bench.slice(bench.indexOf('function weights('),bench.indexOf('// Own the middle'))+'\nreturn packed;')();
const pf=path.join(build,'ffmpeg');
const extract=(file,...args)=>execFileSync(pf,['-nostdin','-v','error','-threads','1','-i',file,
    '-filter_threads','1',...args,'-fps_mode','passthrough','-threads:v','1','-f','rawvideo','-'],
    {maxBuffer:8*1024*1024,timeout:30000});
const area='split=2[grayin][colorin];[grayin]scale=32:32:flags=area,format=gray[yl];'+
    '[colorin]scale=32:32:flags=area,format=yuv444p,extractplanes=u+v[cb][cr];[yl][cb][cr]vstack=inputs=3';
const pixels=width*height, plane=1024, frame=3*plane;
function deck(source,file){
    const {times}=source, count=times.length;
    const rgba=Buffer.from(source.raw,'base64'), raw=extract(file,'-pix_fmt','yuv420p');
    assert.equal(rgba.length,count*pixels*4);
    assert.equal(raw.length,count*pixels*3/2);
    const native=extract(file,'-vf',area,'-pix_fmt','gray');
    assert.equal(native.length,count*frame);
    const inputs=times.map((timeUs,i)=>({timeUs,image:{width,height,
        data:rgba.subarray(i*pixels*4,(i+1)*pixels*4)}}));
    const web=Buffer.concat(packed(inputs,0).map(f=>f.thumbnail));
    assert.equal(web.length,native.length);
    // Native limited-range Y straight to full-range gray, exact rectangular areas.
    // Reuse the browser's geometry and quantize only at the end for the second trial.
    const expand=v=>Math.min(255,Math.max(0,Math.round((v-16)*255/219)));
    const rounded=Buffer.from(native), exact=Buffer.from(native);
    for(let f=0;f<count;f++){
        const start=f*pixels*3/2;
        for(let y=0;y<32;y++) for(let x=0;x<32;x++){
            let sum=0, round=0;
            for(let ty=y*height;ty<(y+1)*height;){
                const py=Math.floor(ty/32),endy=Math.min((py+1)*32,(y+1)*height);
                for(let tx=x*width;tx<(x+1)*width;){
                    const px=Math.floor(tx/32),endx=Math.min((px+1)*32,(x+1)*width);
                    const w=(endy-ty)*(endx-tx), value=raw[start+py*width+px];
                    sum+=w*value;
                    round+=w*expand(value);
                    tx=endx;
                }
                ty=endy;
            }
            exact[f*frame+y*32+x]=expand(sum/pixels);
            rounded[f*frame+y*32+x]=Math.round(round/pixels);
        }
    }
    const webGray=Buffer.from(native), webColor=Buffer.from(web);
    for(let i=0;i<count;i++){
        web.copy(webGray,i*frame,i*frame,i*frame+plane);
        native.copy(webColor,i*frame,i*frame,i*frame+plane);
    }
    return {times,planes:{native,webGray,webColor,web,exact,rounded}};
}
function measure(a,b,method){
    const na=a.times.length,nb=b.times.length;
    const data=Buffer.concat([a.planes[method],b.planes[method]]);
    const times=Uint32Array.from([...a.times,...b.times]);
    const hp=api.frame_buffer(), tp=api.clock_buffer();
    new Uint8Array(api.memory.buffer,hp,data.length).set(data);
    new Uint32Array(api.memory.buffer,tp,times.length).set(times);
    const n=api.match_frames(na,nb);
    assert(n>=0 && n<=Math.min(na,nb));
    const ptr=api.pair_buffer(), map=new Uint32Array(api.memory.buffer,ptr,n*6);
    const jsRows=Array.from({length:n},(_,i)=>Array.from(map.subarray(i*6,i*6+3)));
    const clocks=Buffer.alloc(8+times.byteLength);
    [na,nb,...times].forEach((t,i)=>clocks.writeUInt32LE(t,4*i));
    const nativeRows=JSON.parse(execFileSync(driver,[],{input:Buffer.concat([clocks,data]),timeout:30000}));
    assert.deepEqual(nativeRows,jsRows);
    return nativeRows;
}
function score(c,rows){
    const a=c.left,b=c.right;
    const valid=(i,j)=>a[i]===b[j] && a.indexOf(a[i])===a.lastIndexOf(a[i]) &&
        b.indexOf(b[j])===b.lastIndexOf(b[j]);
    const id=([i,j])=>i+','+j;
    const old=new Map(c.native[0].map(r=>[id(r),r[2]]));
    const fresh=new Map(rows.map(r=>[id(r),r[2]]));
    const changes=(rs,m)=>rs.filter(r=>valid(...r)&&!m.has(id(r))).map(r=>r.slice(0,2));
    const wrong=rows.filter(([i,j])=>a[i]!==b[j]).map(r=>r.slice(0,2));
    const ambiguous=rows.filter(([i,j])=>a[i]===b[j]&&!valid(i,j)).map(r=>r.slice(0,2));
    const distances=rows.filter(r=>old.has(id(r)) && old.get(id(r))!==r[2]).length;
    return {correct:rows.length-wrong.length-ambiguous.length,wrong,ambiguous,
        gained:changes(rows,old),lost:changes(c.native[0],fresh),distances,sha256:sha(JSON.stringify(rows))};
}
module.exports={deck,measure};
if(require.main===module){
    execFileSync('python3',['-IB',path.join(__dirname,'first-summary.py'),trace,'--verify',path.join(__dirname,'first-results.json')]);
    const tests=JSON.parse(fs.readFileSync(trace)).cases;
    const out=[],tmp=fs.mkdtempSync(path.join(os.tmpdir(),'planes-'));
    try {
        const [side,count,ga,gb,types]=groups.find(g=>g[0]===27);
        for(const type of types){
            const {a,b,ap,bp,name}=sample(f=>path.join(tmp,f),side,count,ga,gb,type);
            const c=tests.find(c=>c.name===name),x=deck(a,ap),y=deck(b,bp);
            assert.deepEqual(c.at,a.times);assert.deepEqual(c.bt,b.times);
            const summary={name};
            for(const key of Object.keys(x.planes)){
                const rows=measure(x,y,key);
                assert.deepEqual(rows,measure(y,x,key).map(([j,i,d])=>[i,j,d]));
                if(key==='web')assert.deepEqual(rows,c.outcomes[0].before);
                summary[key]=score(c,rows);
                summary[key].planes=sha(Buffer.concat([x.planes[key],y.planes[key]]));
            }
            out.push(summary);
            console.error(name,Object.values(summary).slice(1).map(s=>s.correct).join('/'));
        }
        if(expected){
            assert.deepEqual(out,JSON.parse(fs.readFileSync(expected)));
            console.log('Verified all plane, distance and pair digests, both directions');
        }else console.log(JSON.stringify(out));
    }finally {fs.rmSync(tmp,{recursive:true,force:true});}
}
