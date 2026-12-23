# What the first pass actually missed

Christi Kennedy · Ensomnia Labs · Beta 7 diagnostics · December 22, 2026

The [isolated endpoint test](OUTPUT.md#independent-endpoint-controls) supplied good matches on both sides of an edit. Here we gave the matcher the complete clips, with no hints about the edit. **The endpoint retry added zero pairs in 38 comparisons.** The harder encodes left many one to four picture holes on either side of the cut. Filling those holes looked promising until we tried subtle changes to the picture.

All results below use generated, silent AVC. The tests leave both the player and matcher unchanged. Nothing here enters the [fixed replay](https://github.com/groovybits/videobench/blob/0492e9c081860da153013499268c1313ba013fbb/tests/suite/BETA7.md#fixed-replay).

## Measured first pass

[Case results and digests](first-results.json) · [Input generator](first-media.cjs) · [Browser driver](first-pass.cjs) · [Native verifier](first-native.py) · [Scorer](first-summary.py)

| Group | Interface | Unique correct / eligible | Missed | Wrong / returned | Ambiguous |
| --- | --- | ---: | ---: | ---: | ---: |
| Initial 26 | Chrome and Firefox, each | 1,389 / 1,389 | 0 | 2 / 1,394 | 3 |
| Initial 26 | Rust CLI | 1,389 / 1,389 | 0 | 2 / 1,394 | 3 |
| Initial 26 | FFmpeg framealign | 1,389 / 1,389 | 0 | 2 / 1,394 | 3 |
| Further 12 | Chrome and Firefox, each | 530 / 638 | 108 | 2 / 533 | 1 |
| Further 12 | Rust CLI | 485 / 638 | 153 | 2 / 488 | 1 |
| Further 12 | FFmpeg framealign | 485 / 638 | 153 | 2 / 488 | 1 |

Each case ran in both orders and counts once. Exact pre-encode RGB identity appearing once on both sides is eligible. An accepted repeated identity is ambiguous. A different original counts as wrong even if the delivered pixels are indistinguishable. These extra outputs sit outside the eligible count. A perfect count of unique pairs alone can hide errors.

* The source is a 160×90, 24 fps test pattern. The first eight edits reduce 13 pictures to one, with 16 on either side. The next 18 reduce 33 to one with 32 on either side. CRFs are 14 and 25. GOP limits are 24/24, 12/31 and 37/15. Controls include a small moving patch, repeated sequences, long holds, a timestamp step, foreign pictures and partial replacements.
* For the further 12 we set the GOP limits to 19/47 and CRFs to 19/31. We changed the edit to 39 pictures becoming one between 27-picture runs, moved the replacement and included low-contrast changes and a flash present on both sides. These variables change together. The comparison cannot isolate the effect of GOP size.
* FFmpeg supplied all decoded RGBA frames to VideoBench with FFprobe presentation times. Chrome 159 and Firefox 153 produced identical maps and distances. This bypasses browser capture and says nothing about dropped callbacks. The browser retry made two probes per direction in the initial group, zero in the next, and added or removed nothing.
* The CLI and Rust-backed filter agreed on every coordinate and distance. The test checks source PTS against FFprobe and the ordered SHA-256 hashes of **both** YUV output pads against independent decodes. Browser and native inputs follow different pixel paths. The 45-pair count difference needs a separate input comparison.

[Reviewing an already accepted edge](flank-review.cjs) located all four ambiguous returns by checking competing pictures inside the cut. An 8×8 color residual compared with eight consecutive neighbors flagged both wrong initial replacements. The check missed both lower-contrast wrong replacements in the further 12. No unique correct pair was flagged. These flags changed no outputs.

## Testing the short gaps

[Proposals by case](short-results.json) · [Local comparison](short-gap.cjs) · [Additional checks](short-guard.cjs) · [Controls](short-test.cjs)

For holes of the same length on both decks, bounded by two actual matches, try one through four missing pictures with uniform timestamps. In at least two of nine regions, the proposed pair must beat every competing picture between the anchors, including the anchors, by more than a factor of two in squared RGB error in both directions. Reject a strong contrary vote or an 8×8 mean brightness error above 16. A wider check also searches up to 16 pictures on either side in both decks for a competing whole picture.

| Offline proposal | Native misses found / 153 | Browser misses found / 108 | First 36 controls | Further 35 controls |
| --- | ---: | ---: | ---: | ---: |
| Local only | 152 | 106 | 6 / 6 / 6 | 4 / 8 / 4 |
| Wider competition | 152 | 106 | 6 / 6 / 0 | 4 / 8 / 0 |
| Wider plus fixed patch veto | 0 | 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Wider plus temporal patch veto | 117 | 79 | 5 / 3 / 0 | 3 / 5 / 0 |

Control cells give **correct / wrong / ambiguous proposals**. The first two columns use actual maps from the further 12 above. In those maps all proposed additions were correct in both orders and no earlier row moved. The same test pattern recurs. The 152 and 106 additions cover only 16 and 14 distinct index pairs respectively. They are hypothetical additions to the measured maps, with no effect on existing wrong returns.

For separate negative controls we supplied known neighbors and hid one decision. Six positions each received a clean picture, an adjacent picture, two brightness changes, a foreign picture and a distant duplicate. Five different positions each received a clean picture, an adjacent picture, three changes in brightness or color, a distant duplicate and a timing disruption. All five timing disruptions stayed unanswered. The further 35 were added after seeing the first 36. We tried the temporal rule after inspecting both groups. These exploratory checks reuse source material.

Looking farther removed all ten ambiguous proposals while retaining all ten clean proposals. Fourteen wrong proposals still passed. A fixed veto for a consistent color or brightness difference across all four quarters of a 10×10 patch rejected everything. Requiring the patch to stay stable on one deck and change relative to both neighboring anchors on the other reduced the wrong proposals to eight. **None of these rules is ready for automatic matching.**

## When the encoded files are identical

[Byte comparisons](short-proof.json) · [Reproduction](short-proof.cjs)

Three of the eight wrong temporal proposals have a hard limit. We independently recreated each edit and encoded a clean copy under exactly the same settings. A separate uncompressed 4:2:0 conversion preserved a difference in each case. The entire MP4, extracted Annex B stream and all 48 decoded YUV and RGBA pictures then matched byte for byte.

| Edit | RGB bytes changed | Uncompressed 4:2:0 bytes changed | Different decoded pixels at edit | Identical MP4 |
| --- | ---: | ---: | ---: | --- |
| faint-19 | 424 | 203 | 0 | yes |
| dark-5 | 390 | 309 | 0 | yes |
| dark-41 | 573 | 209 | 0 | yes |
| faint-13 | 368 | 230 | 779 | no |
| dark-17 | 377 | 281 | 386 | no |

The last two cases check that a surviving change is detectable. For the three identical deliveries, even looking through every picture cannot determine which original reached the encoder. Keep all eight errors in the strict score. The next useful question is how to detect the **five surviving differences** without dropping clean pictures. Independent source evidence would be needed to prove identity in the other three.

## Reproduce

Use the [browser dependencies](README.md#reproduce) with FFmpeg and FFprobe 9.0.1, Node 24, Playwright 1.62.1 and Python 3 on Apple silicon. Set PLAYER to [the VideoBench preview](https://github.com/groovybits/videobench/tree/0492e9c081860da153013499268c1313ba013fbb), BUILD to a directory containing the paired executables from [FrameAlign](https://github.com/groovybits/framealign/tree/6117138ec8f0f28098c8e4709f9ea8c7b0402038) and [FFmpeg PHAlign](https://github.com/groovybits/ffmpeg-phalign/tree/e2ae64e5d813fe0414226bdd9781489e6b5f55ad), and CHROME_PATH to Chrome. Run from this directory.

```sh
set -eu
out=$(mktemp -d)
export CHROME_PATH
node --test flank-review.test.cjs
node first-pass.cjs "$PLAYER" "$BUILD" > "$out/maps.json"
python3 -IB first-summary.py "$out/maps.json" --verify first-results.json
VIDEOBENCH_FIREFOX=1 node first-pass.cjs "$PLAYER" "$BUILD" "$out/maps.json" > "$out/firefox.json"
python3 -IB first-summary.py "$out/firefox.json" --verify first-results.json
node short-test.cjs "$out/maps.json" short-results.json
node short-proof.cjs short-results.json short-proof.json
python3 -IB short-audit.py
```

The optional third argument to first-pass.cjs reuses verified native rows for Firefox. It requires the complete regenerated case to match the Chrome result. Both browser runs use the pinned production comparison function in the preview with an isolated test hook. The recorded distances and hashes can depend on the encoder and build. Omit the final verification arguments from the summary, short test and byte check to inspect new results. [The offline audit](short-audit.py) checks the saved tables without encoding or launching a browser.
