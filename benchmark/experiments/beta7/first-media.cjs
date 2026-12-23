// SPDX-License-Identifier: LGPL-2.1-or-later
// Deterministic, silent, generated AVC controls.
const assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const ff=(args,input)=>execFileSync('ffmpeg',['-nostdin','-v','error','-n','-threads','1',...args],{input,maxBuffer:8*1024*1024});
const width=160,height=90,size=width*height*3;
const input=ff(['-f','lavfi','-i','testsrc2=size=160x90:rate=24','-frames:v','98','-f','rawvideo','-pix_fmt','rgb24','-']);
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
function encode(path,pictures,crf,jump=false,gop=24) {
    ff(['-f','rawvideo','-pix_fmt','rgb24','-video_size','160x90','-framerate','24','-i','pipe:0',
        ...(jump?['-vf','setpts=PTS+gte(N\\,16)*3']:[]),'-fps_mode','passthrough',
        '-c:v','libx264','-threads:v','1','-preset','veryfast','-pix_fmt','yuv420p','-g',String(gop),
        '-sc_threshold','0','-bf','2','-crf',String(crf),path],Buffer.concat(pictures));
    const raw=ff(['-i',path,'-fps_mode','passthrough','-threads:v','1','-f','rawvideo','-pix_fmt','rgba','-']);
    assert.equal(raw.length,pictures.length*width*height*4);
    const times=JSON.parse(execFileSync('ffprobe',['-v','error','-select_streams','v:0',
        '-show_entries','frame=best_effort_timestamp_time','-of','json',path])).frames
        .map(r=>Math.round(+r.best_effort_timestamp_time*1e6));
    assert.deepEqual(times,pictures.map((_,i)=>Math.round((i+(jump&&i>=16?3:0))*1e6/24)));
    return {times,raw:raw.toString('base64')};
}
const small=['left','right','quiet-left','quiet-right','duplicate','hold','clock-step','unrelated-center'];
const long=['left','right','duplicate','hold','repeat-block','hold-across','replace-left','replace-right','unrelated-center'];
// Freeze extra controls with new lengths, encodes, patch sizes and positions.
const challenge=['left','right','duplicate','hold-across','flash-left','flash-right',
    'replace-left','replace-right','low-left','low-right','repeat-block','unrelated-center'];
const groups=[[16,13,24,24,small],[32,33,12,31,long],[32,33,37,15,long],[27,39,19,47,challenge]];

function sample(fixture,side,count,ga,gb,type) {
    const start=side, end=start+count-1;
    const name=type+'-'+ga+'-'+gb;
    const source=Array.from({length:side*2+count},(_,i)=>type.startsWith('quiet')?quiet(i):original(i));
    if(type==='duplicate')source[end]=source[start];
    if(type==='hold')source.fill(source[start],start,end+1);
    if(type==='hold-across')source.fill(source[start],start-7,end+8);
    if(type==='repeat-block')for(let i=end-7;i<=end;i++)source[i]=source[start+i-end+7];
    const extra=side===27;
    if(type.startsWith('flash-')){
        // Real shared detail inside an otherwise heavily compressed picture.
        const k=type.endsWith('left')?start:end;
        source[k]=Buffer.from(source[k]);
        for(let y=23;y<37;y++)source[k].fill(248,3*(width*y+101),3*(width*y+115));
    }
    let target=type.endsWith('right')?source[end]:source[start];
    if(type==='unrelated-center')target=original(source.length);
    if(type.startsWith('replace-') || type.startsWith('low-')){
        // A replacement with the same background and a changed patch.
        target=Buffer.from(target);
        const [top,left,size]=extra?[21,95,14]:[36,71,10];
        for(let y=top;y<top+size;y++)for(let x=left;x<left+size;x++){
            const at=3*(width*y+x);
            for(let c=at;c<at+3;c++)
                target[c]=type.startsWith('low-')?Math.min(255,target[c]+20):238;
        }
        assert(!source.some(frame=>frame.equals(target)));
    }
    const edit=[...source.slice(0,start),target,...source.slice(end+1)];
    const ap=fixture(name+'-a.mp4'), bp=fixture(name+'-b.mp4');
    const a=encode(ap,source,extra?19:14,false,ga), b=encode(bp,edit,extra?31:25,type==='clock-step',gb);
    return {name,source,edit,ap,bp,a,b};
}
module.exports={width,height,groups,sample,original,encode};
