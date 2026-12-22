// SPDX-License-Identifier: LGPL-2.1-or-later
// Research only. Retry holes across bounded comparison windows.
// A stable offset only proposes an interval. Match every picture again.
export async function bridgeWindows(sequences, baseline, compare, signal) {
    const CONTEXT=16, MAX=300;
    const result=[];
    for (let k=0;k<baseline.length;k++) {
        const p=baseline[k];
        result.push(p);
        const q=baseline[k+1];
        // Only retry a trailing hole when both files end together after
        // rebasing. Never extend through a one-sided tail or leading hold.
        const after=q ? CONTEXT : 0;
        if (k<CONTEXT-1 || k+after>=baseline.length) continue;
        const gap=(q?.reference ?? sequences[0].length)-p.reference-1;
        if (gap<1 || gap+CONTEXT+after>MAX ||
            gap!==(q?.candidate ?? sequences[1].length)-p.candidate-1) continue;
        const left=p.reference+1-CONTEXT, right=p.candidate+1-CONTEXT;
        const length=gap+CONTEXT+after;
        const a=sequences[0].slice(left,left+length), b=sequences[1].slice(right,right+length);
        if (a.length!==length || b.length!==length) continue;
        const offset=b[0].timeUs-a[0].timeUs;
        if (a.some((sample,i)=>sample.interrupted || b[i].interrupted ||
            !Number.isSafeInteger(sample.timeUs) || !Number.isSafeInteger(b[i].timeUs) ||
            Math.abs(b[i].timeUs-sample.timeUs-offset)>1 ||
            (i && (sample.timeUs<=a[i-1].timeUs || b[i].timeUs<=b[i-1].timeUs)))) continue;
        // Require consecutive anchors and a single unbroken time grid.
        if (a.some((sample,i)=>Math.abs(sample.timeUs-a[0].timeUs-
            (a.at(-1).timeUs-a[0].timeUs)*i/(length-1))>1)) continue;
        if (!baseline.slice(k+1-CONTEXT,k+1+after).every((row,i)=>{
            const n=i<CONTEXT?i:i+gap;
            return row.reference===left+n && row.candidate===right+n;
        })) continue;
        const check=(x,y)=>compare([x,y],{a:x[0].timeUs,b:y[0].timeUs},signal);
        const complete=rows=>rows.length===length &&
            rows.every((row,i)=>row.reference===i && row.candidate===i &&
                Number.isFinite(row.distance) && row.distance>=0);
        signal.throwIfAborted();
        const forward=await check(a,b);
        if (!complete(forward)) continue;
        signal.throwIfAborted();
        const reverse=await check(b,a);
        if (!complete(reverse) || reverse.some((row,i)=>row.distance!==forward[i].distance)) continue;
        for (let i=CONTEXT;i<CONTEXT+gap;i++)
            result.push({...forward[i],reference:left+i,candidate:right+i});
    }
    signal.throwIfAborted();
    return result;
}
