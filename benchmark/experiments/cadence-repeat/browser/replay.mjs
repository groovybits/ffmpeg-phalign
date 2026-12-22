// Replay exactly the packed frames used by the actual browser. Compare all six
// fields returned by the native and WASM implementations, including cadence.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFileSync, writeFileSync} from 'node:fs';
const sha = input => createHash('sha256').update(input).digest('hex');
const modes = process.argv[2]==='base' ? ['base'] : ['base','trial'];
const summary={};
let standard;
for(const build of modes){
  const bytes=readFileSync(build+'.wasm');
  const {instance:{exports:e}}=await WebAssembly.instantiate(bytes,{});
  const directions={};
  let forward;
  for(const side of ['forward','reverse']){
    const reverse=side==='reverse';
    const name=build+'-'+side;
    const input=readFileSync(name+'.bin');
    const {map,truth}=JSON.parse(readFileSync(name+'.json'));
    const base=JSON.parse(readFileSync('base-'+side+'.json'));
    assert.deepEqual(input,readFileSync('base-'+side+'.bin'),'input pixels and clocks changed between runs');
    assert.deepEqual(truth,base.truth);
    const [na,nb]=[input.readUInt32LE(0),input.readUInt32LE(4)];
    const off=8+(na+nb)*4;
    assert.equal(input.length,off+(na+nb)*3072);
    const left=input.subarray(off,off+3072*na), right=input.subarray(off+3072*na);
    if(!standard)standard=[left,right];
    assert.deepEqual(standard,reverse?[right,left]:[left,right]);
    const f=e.frame_buffer(),c=e.clock_buffer();
    new Uint8Array(e.memory.buffer,f,(na+nb)*3072).set(input.subarray(off));
    new Uint8Array(e.memory.buffer,c,(na+nb)*4).set(input.subarray(8,off));
    const n=e.match_frames(na,nb), ptr=e.pair_buffer();
    assert.equal(n,map.length);
    const rows=Array.from({length:n},(_,i)=>[...new Uint32Array(e.memory.buffer,ptr+i*24,6)]);
    const native=execFileSync('./'+build+'-native',{input,encoding:'utf8'}).trim().split('\n').map(x=>x.split(' ').map(Number));
    assert.deepEqual(rows,native,'WASM/native mismatch');
    assert.deepEqual(map,rows.map(r=>r.slice(0,2)),'WASM/browser mismatch');
    if(!reverse)forward=map;
    else assert.deepEqual(map,forward.map(([i,j])=>[j,i]),'opposite direction picked a different lock');
    assert(map.every(([i,j],k)=>i>=0 && j>=0 && i<na && j<nb && (!k || (map[k-1][0]<i && map[k-1][1]<j))));
    const wrong=map.filter(([i,j])=>reverse?truth[i]!==j:truth[j]!==i);
    const lost=base.map.filter(([i,j])=>!map.some(([x,y])=>x===i && y===j));
    assert.deepEqual(wrong,[],'wrong source identity');
    assert.deepEqual(lost,[],'lost baseline lock');
    const states={};
    for(const row of readFileSync(name+'.csv','utf8').trim().split('\n').slice(1)){
      const state=row.split(',')[1];
      states[state]=(states[state]||0)+1;
    }
    const gain=n-base.map.length;
    directions[side]={input_sha256:sha(input),matches:n,expected:Math.min(na,nb),wrong:wrong.length,lost:lost.length,gain,states};
    console.log(build,side,JSON.stringify(directions[side]));
  }
  summary[build]={wasm_sha256:sha(bytes),directions};
}
writeFileSync('evidence.json',JSON.stringify(summary,null,2)+'\n');
