// Replay decoded testsrc2 controls in both directions on native + WASM snapshots.
// The same packed pixels and clocks go to both versions and the reverse is
// synthesized by swapping deck buffers, not by synthesizing new frame content.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync,writeFileSync} from 'node:fs';

const engines={};
for (const name of ['base','trial']) {
  const {instance}=await WebAssembly.instantiate(readFileSync(name+'.wasm'),{});
  engines[name]=instance.exports;
}
function run(name,input) {
  const na=input.readUInt32LE(), nb=input.readUInt32LE(4), off=8+(na+nb)*4;
  const e=engines[name];
  const f=e.frame_buffer(), c=e.clock_buffer();
  new Uint8Array(e.memory.buffer,f,(na+nb)*3072).set(input.subarray(off));
  new Uint8Array(e.memory.buffer,c,(na+nb)*4).set(input.subarray(8,off));
  const n=e.match_frames(na,nb), ptr=e.pair_buffer();
  const rows=Array.from({length:n},(_,k)=>[...new Uint32Array(e.memory.buffer,ptr+24*k,6)]);
  const raw=execFileSync('./'+name+'-native',{input,encoding:'utf8'}).trim();
  assert.deepEqual(rows,raw?raw.split('\n').map(x=>x.split(' ').map(Number)):[],'WASM/native mismatch');
  return rows.map(([i,j])=>[i,j]);
}
function swap(input) {
  assert.equal(input.readUInt32LE(),48);
  assert.equal(input.readUInt32LE(4),60);
  return Buffer.concat([input.subarray(4,8),input.subarray(0,4),input.subarray(200,440),
     input.subarray(8,200),input.subarray(440+48*3072),input.subarray(440,440+48*3072)]);
}

const results=[];
const controls=JSON.parse(readFileSync('controls/truth.json'));
for(const [key,truth] of Object.entries(controls)){
  const raw=readFileSync('controls/'+key+'.bin');
  for(const reverse of [false,true]){
    const input=reverse?swap(raw):raw;
    const [base,trial]=['base','trial'].map(name=>run(name,input).map(([i,j])=>reverse?[j,i]:[i,j]));
    const correct=([i,j])=>truth[j]===i;
    const extra=(now,prior)=> now.filter(([i,j])=>!prior.some(([x,y])=>x===i&&y===j));
    const adds=extra(trial,base), lost=extra(base,trial);
    const wrong=adds.filter(p=>!correct(p));
    const item={key,reverse,base:base.length,trial:trial.length,baseWrong:base.filter(p=>!correct(p)).length,
      addedCorrect:adds.length-wrong.length,addedWrong:wrong,lost};
    results.push(item);
    console.log(key,reverse?'B→A':'A→B',base.length,trial.length,'base wrong',item.baseWrong,'new wrong',wrong,'lost',lost);
  }
}
writeFileSync('controls-evidence.json',JSON.stringify(results,null,2)+'\n');
assert(results.every(r=>!r.addedWrong.length && !r.lost.length),'regression on conversion controls');

// Reuse the identical conversion while corrupting only the clock evidence.
for(const reverse of [false,true]) {
  const data=readFileSync('base-forward.bin');
  const baseline=run('base',reverse?swap(data):data);
  const candidate=run('trial',reverse?swap(data):data);
  assert(candidate.length>baseline.length,'expected an observed clean gain');
  for (const mode of ['fractional','equal','non-increasing','unstable','unrelated-offset']) {
    const input=Buffer.from(data);
    for(let i=0;i<108;i++) {
      const ptr=8+i*4, t=input.readUInt32LE(ptr);
      const value = mode==='fractional' ? Math.round(t*1.001)
         : mode==='equal' ? Math.round((i<48?i:i-48)*1e6/24)
         : mode==='non-increasing' ? (i===54?input.readUInt32LE(ptr-4):t)
         : mode==='unstable' ? t+(i%2)*9000
         : t+(i<48?135000:6500000);
      input.writeUInt32LE(value,ptr);
    }
    const observed=run('trial',reverse?swap(input):input);
    const expected=['fractional','unrelated-offset'].includes(mode)?candidate:baseline;
    assert.deepEqual(observed,expected,'unexpected change with '+mode);
    console.log('clock',mode,reverse?'B→A':'A→B',observed.length);
  }
}
