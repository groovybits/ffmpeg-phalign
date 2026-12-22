"""Derive a temporary probe from the pinned VideoBench conversion test."""
from pathlib import Path
p=Path('tests/ui/conversion.cjs')
s=p.read_text()
s=s.replace("    await click('clear');","""    await click('clear');
    // Copy the packed inputs before the worker takes ownership of them.
    await p.evaluate(()=>{
        const post=Worker.prototype.postMessage;
        Worker.prototype.postMessage=function(data, ...args) {
            if(data.pixels && data.clocks) {
                const frame=new Uint8Array(8 + data.clocks.byteLength + data.pixels.length);
                const view=new DataView(frame.buffer);
                view.setUint32(0,data.na,true); view.setUint32(4,data.nb,true);
                frame.set(new Uint8Array(data.clocks.buffer),8);
                frame.set(data.pixels,8+data.clocks.byteLength);
                let s='';
                for(let i=0;i<frame.length;i+=8192)s+=String.fromCharCode(...frame.subarray(i,i+8192));
                window.cadenceTrial=btoa(s);
            }
            return post.call(this,data,...args);
        };
    });""")
start=s.index('        assert.equal(n,36,')
s=s[:start]+"""        const {writeFileSync} = require('node:fs');
        const tag = process.env.TRIAL || 'base';
        const name = tag+'-'+(reverse?'reverse':'forward');
        const map = paired.map(r=>[Number(r[5])-1,Number(r[8])-1]);
        const truth = b30.map(h=>a24.indexOf(h));
        assert(truth.every(i=>i>=0));
        const packed=Buffer.from(await p.evaluate(()=>window.cadenceTrial),'base64');
        assert.equal(packed.length,8+108*(4+3072));
        writeFileSync(name+'.bin',packed);
        writeFileSync(name+'.json',JSON.stringify({map,truth},null,1)+'\\n');
        writeFileSync(name+'.csv',rows.join('\\n')+'\\n');
        if(tag==='base')assert.equal(n,36);
        else {
            const prior=JSON.parse(readFileSync('base-'+(reverse?'reverse':'forward')+'.json'));
            assert.deepEqual(truth,prior.truth);
            for(const pair of prior.map)assert(map.some(p=>p[0]===pair[0]&&p[1]===pair[1]),'lost lock '+pair);
            console.log('Added',n-prior.map.length,'verified pairs; retained',prior.map.length,'locks.');
        }
"""+s[s.index('        assert.match(clocks,'):].replace(
    r"assert.match(await p.locator('.cd-totals').innerText(),/12 gaps with A ×[12] . B ×[12]/);",
    """const counts = await p.locator('.cd-totals').innerText();
        if (n === 36) assert.match(counts,/12 gaps with A ×[12] . B ×[12]/);
        if (n === 48) {
            assert(counts.includes(reverse?'12 gaps with A ×1 / B ×0':'12 gaps with A ×0 / B ×1'),counts);
            // Byte-identical RGBA previews get the stronger repeat label.
            // Lossy encoding often changes a handful of pixels.
            const extras=parsed.filter(r=>r[1]!=='pair');
            assert.equal(extras.length,12);
            for(const r of extras) {
                assert(['repeat',reverse?'drop':'insert'].includes(r[1]),r[1]);
                const i=Number(r[reverse?5:8])-1;
                assert(truth[i]===truth[i-1] || truth[i]===truth[i+1]);
            }
        }""")
Path('tests/ui/capture.cjs').write_text(s)
