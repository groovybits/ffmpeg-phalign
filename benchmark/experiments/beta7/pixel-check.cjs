// SPDX-License-Identifier: LGPL-2.1-or-later
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const {groups,sample}=require('./first-media.cjs');
const [build,report,trace]=process.argv.slice(2);
execFileSync('python3',['-IB',path.join(__dirname,'first-summary.py'),trace,'--verify',path.join(__dirname,'first-results.json')]);
const inputs=JSON.parse(fs.readFileSync(trace)).cases;
const digest=rows=>createHash('sha256').update(JSON.stringify(rows)).digest('hex');
const [side,count,ga,gb,types]=groups.find(g=>g[0]===27);
const records=JSON.parse(fs.readFileSync(report));
assert.equal(records.length,types.length);
const diff=[];
for(const [i,row] of records.entries()){
    assert.equal(row.name,types[i]+'-'+ga+'-'+gb);
    const source=inputs.find(c=>c.name===row.name);
    assert.equal(row.web.sha256,digest(source.outcomes[0].before));
    assert.equal(row.webGray.sha256,row.web.sha256);
    assert.equal(row.webColor.sha256,row.native.sha256);
    if(row.native.sha256!==digest(source.native[0]))diff.push(row.name);
}
assert.deepEqual(diff,['hold-across-19-47']);
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'profiles-'));
try {
    const {name,ap,bp}=sample(f=>path.join(tmp,f),side,count,ga,gb,'hold-across');
    const reference=inputs.find(c=>c.name===name).native[0];
    const trials=JSON.parse(execFileSync('python3',['-IB',path.join(__dirname,'pixel-profile.py'),build,ap,bp]));
    assert.equal(digest(trials.file),records.find(r=>r.name===name).native.sha256);
    assert.deepEqual(trials.cadence,trials.file);
    assert.deepEqual(trials.regional,reference);
    assert.deepEqual(trials.file,reference.filter(([i,j])=>i!==73 || j!==35));
    assert(reference.some(([i,j,d])=>i===73 && j===35 && d===2));
    for(const [key,rows] of Object.entries(trials))console.log(key,rows.length,
        JSON.stringify(reference.filter(r=>!rows.some(s=>s[0]===r[0] && s[1]===r[1]))));
    console.log('full',reference.length);
}finally {fs.rmSync(tmp,{recursive:true,force:true});}
