"""Recreate pre-encode truth controls and use the real VideoBench decoder, one A/B pass per pair."""
from pathlib import Path
import sys,json,tempfile,subprocess
sys.path.insert(0, str(Path('..').resolve()))
import controls
root=Path.cwd()
script=Path('tests/ui/capture.cjs').read_text()
out=Path('tests/ui/captures.cjs')
out.write_text(script[:script.index('    const b=fixture')]+script[script.index("    await click('clear');"):script.index('    // Hash')]+"""
    for (const [name,files] of Object.entries(JSON.parse(readFileSync('controls-index.json')))) {
        await p.evaluate(()=>window.cadenceTrial='');
        for (const [i,side] of ['a','b'].entries()) await p.locator('#'+side).setInputFiles(files[i]);
        await click('compare');
        await done();
        const packed=Buffer.from(await p.evaluate(()=>window.cadenceTrial),'base64');
        console.log(name,packed.length,await text('count'));
        assert.equal(packed.length,8+108*(4+3072));
        require('node:fs').writeFileSync('controls/'+name+'.bin',packed);
    }
});
""")
Path('controls').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=root) as folder:
    cases = {}
    expected={}
    for name,a,b,truth in controls.cases(folder):
        expected[name]=truth
        if not Path('controls',name+'.bin').exists():
            cases[name]=[str(a),str(b)]
    index=Path('controls-index.json')
    index.write_text(json.dumps(cases))
    Path('controls/truth.json').write_text(json.dumps(expected))
    try:
        if cases:subprocess.run(['node',str(out)],check=True)
    finally:index.unlink(missing_ok=True)
