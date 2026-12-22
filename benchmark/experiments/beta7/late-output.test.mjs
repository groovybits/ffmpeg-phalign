// SPDX-License-Identifier: LGPL-2.1-or-later
// Exercise the real decodeWindow lifecycle without assuming browser scheduling.
import test from 'node:test';
import assert from 'node:assert/strict';
import {decodeWindow} from './clock.mjs';

for (const timing of ['in close','after close']) test('short read with pending output '+timing, async t=>{
  const events=[], projected=[];
  const track={rows:[0,1,2].map((offset)=>({us:offset*1000,key:!offset,size:1,offset})),config:{codedWidth:16,codedHeight:16}};
  const file=new Blob([new Uint8Array(3)]);
  const short=file.slice(0,2);
  function send(output,id,us) {
    let closed=0;
    output({timestamp:us,owner:id,codedWidth:16,codedHeight:16,displayWidth:16,displayHeight:16,
            visibleRect:{x:0,y:0,width:16,height:16},close(){closed++;}});
    assert.equal(closed,1);
    events.push([id,us]);
  }
  let count=0,late;
  class Decoder {
    constructor({output}) {this.output=output; this.id=++count; this.state='unconfigured';}
    configure() {this.state='configured';}
    decode(chunk) {
      if(this.id===1 && chunk.timestamp===1000) late=()=>send(this.output,this.id,chunk.timestamp);
      else {
        if(this.id===2 && !chunk.timestamp && timing==='after close') late();
        send(this.output,this.id,chunk.timestamp);
      }
    }
    async flush(){}
    close() {
      this.state='closed';
      if(this.id===1 && timing==='in close') late();
    }
  }
  for (const [key,value] of Object.entries({VideoDecoder:Decoder,EncodedVideoChunk:class {
    constructor(chunk) {this.timestamp=chunk.timestamp;}
  }})) {
    const old=Object.getOwnPropertyDescriptor(globalThis,key);
    t.after(()=>{if(old) Object.defineProperty(globalThis,key,old); else delete globalThis[key];});
    Object.defineProperty(globalThis,key,{configurable:true,value});
  }
  const decode=source=>decodeWindow(source,track,0,3000,frame=>{
    projected.push([frame.owner,frame.timestamp]);
    return frame.timestamp;
  });
  await assert.rejects(decode(short),/short packet/);
  const second=await decode(file);
  assert.deepEqual(second.result,[0,1000,2000]);
  assert.equal(second.issued,3);
  assert.equal(second.closed,3);
  assert.deepEqual(events,[[1,0],[1,1000],[2,0],[2,1000],[2,2000]]);
  assert.deepEqual(projected,[[1,0],[2,0],[2,1000],[2,2000]]);
});
