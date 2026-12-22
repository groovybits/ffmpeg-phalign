# When earlier edits change a later frame decision

Ensomnia Labs · Christi Kennedy · December 21, 2026 · v41 diagnostic

**At one H.264 picture, changing three earlier pictures switched the decision. Changing the target itself did not.** This is a regression fixture for the next matcher. No new pairs are admitted or removed by this study.

## Eight controls for the same instant

We used a 48-picture Crew window beginning at 48, independent moving tickers and a five-picture deletion. A33 corresponds to B28. The encoder uses a 15-picture GOP and B28 is a B picture in every variant. Each selected source frame receives 1% of the following frame before encoding. Indices are zero-based.

| Earlier edits at 11, 13, 15 | Source 33 | No edit at 45 | Edit at 45 |
| --- | --- | --- | --- |
| Off | Original | Miss | Miss |
| Off | Blended | Withheld | Withheld |
| On | Original | Correct | Correct |
| On | Blended | False match | False match |

The [eight maps](context.jsonl) each preserve the same 38 other accepted pairs. All eight share the same picture types and keyframe locations. The late edit left B28 byte-identical in each corresponding comparison. **Rejecting all four accepted A33 pairs would lose two good ones.** These are eight versions of one event.

[Toggle only the target](isolate.jsonl) while holding the early and late edits fixed. Only B28 changed in the decoded 43-picture delivery, across all four comparisons. The change affected 21,525 luma samples without the early edits and 34,369 with them. By comparison, turning on the earlier edits together with the target changed 201,966 luma samples there relative to the entirely clean file. That last comparison combines multiple effects. These observations do not identify a specific rate control or prediction mechanism.

The other persistent case, Crew starting at 192 with 1% of the previous picture in A10, still passed in isolation and with four other edits. Neither unaltered target was accepted in its original clean H.264 control.

## Matched clean encodes

The [40 comparisons](measurements.jsonl) cover 18 exact replays of the previous H.264 maps and 22 additional cases. The eight-way test above reuses three of the 40 and adds five more. For each comparison the existing [transport audit](../../../transport.py) checks both input orders, CLI and actual Rust-backed filter, accepted coordinates, hash distances, steps, normalized timestamps and both full decoded YUV outputs. A valid time above a different ticker does not certify identical graphics. Edits and missed valid positions are counted separately.

| Delivery group | Comparisons | Good / eligible | Missed | Wrong / accepted | Blends |
| --- | ---: | ---: | ---: | ---: | ---: |
| Crew H.264 GOP 15, clean and multi-edit | 6 | 223 / 238 | 15 | 4 / 227 | 20 |
| Crew H.264 GOP 15, single edits | 2 | 75 / 84 | 9 | 1 / 76 | 2 |
| Crew and Bus H.264 GOP 10 and 20 | 12 | 420 / 468 | 48 | 28 / 448 | 48 |
| Crew and Bus MPEG-2 GOP 15, clean and multi-edit | 12 | 453 / 472 | 19 | 1 / 454 | 44 |
| Crew MPEG-2 GOP 15, single edits | 2 | 81 / 84 | 3 | 1 / 82 | 2 |
| Mobile H.264 GOP 15 | 3 | 46 / 117 | 71 | 4 / 50 | 12 |
| Mobile MPEG-2 GOP 15 | 3 | 100 / 117 | 17 | 0 / 100 | 12 |

Mobile is an additional Xiph title for this test. It is not a phone recording. The same raw inputs on Mobile produced very different outcomes. The codecs use different quantizers and prediction structures. These are not matched-bitrate results or a codec ranking. Repeated settings share source material. Neither benchmark reserve was used.

## Can subtracting a clean encode separate blends?

Above the ticker, average 4×4 luma cells in the upper 360 lines. Compare the residual against both adjacent donors by signed cosine similarity, keeping the larger score. The matched residual subtracts a clean delivery made with the same encoder recipe. Its template is either an ideal rounded 1% source difference after scaling or an approximation from the decoded reference. The ordinary version uses that approximation and subtracts the geometrically registered reference instead of a clean encode. The scorer knows the time map and geometry. The matcher receives only the two real videos.

For each method, set its cutoff at the maximum among 589 correct interior acceptances on the 18 replayed H.264 cases. Skip file endpoints and both sides of the cut in the diagnostic only. Each score row in source order contains the changed cell count followed by previous and next scores in millionths for ideal, matched and ordinary comparisons.

* Cutoffs were 0.094092, 0.082638 and 0.098216. Only the ideal method flagged any of the 28 remaining GOP 10/20 errors, just two. None flagged the two persistent GOP 15 errors.
* Applied unchanged to Mobile H.264, the ideal rule would have flagged two of four errors **and discarded two correct matches**, positions 40 and 8 on different edits. The ordinary rule flagged nothing. No rule shipped.
* The unaltered delivery compared with itself has zero matched residual by construction. The other valid centers in edited deliveries also enter the controls. A real comparison rarely has an additional exactly matched clean encode or access to the pre-encode pixels.

Next, test evidence at the changed center against the same earlier context. Require separation of the correct and incorrect A33 decisions, preserve the other locks and repeat on disjoint encodes before changing admission.

## Reproduce

Use Python 3.11+ for the offline checks. Media replay also needs NumPy, FFmpeg and ffprobe with libx264 and MPEG-2. The recorded encoder was FFmpeg 9.0.1. Encoder drift can change the fixtures and is a failed reproduction. Set BUILD to a directory containing the [v41 framealign](https://github.com/groovybits/framealign/tree/b2a2136c838bfcadbda6071c263409b31dfb4699) and the corresponding [ffmpeg](https://github.com/groovybits/ffmpeg-phalign/tree/33834de16a455d82a127c59ea723f2081c3dac7c). Set CACHE to the pinned Crew, Bus and Mobile CIF files in the [manifest](../../../sources.json), subject to the [source terms](../../../README.md). Run here with a fresh output folder.

```sh
python3 -IB verify.py
python3 -IB test_verify.py
mkdir replay
python3 -IB run.py --cache "$CACHE" --build "$BUILD" --out replay/measurements.jsonl
python3 -IB context.py --cache "$CACHE" --build "$BUILD" --measurements replay/measurements.jsonl --out replay/context.jsonl
python3 -IB isolate.py --cache "$CACHE" --ffmpeg "$BUILD/ffmpeg" --context replay/context.jsonl --out replay/isolate.jsonl
python3 -IB verify.py replay
for name in measurements context isolate
do
  cmp "$name.jsonl" "replay/$name.jsonl"
done
```

The runner checks 16 GiB plus scratch space by default. Adjust with the same `--floor-gib` on the three media commands. The recorded run used 10 GiB. No recordings, binaries or private paths are in this evidence.
