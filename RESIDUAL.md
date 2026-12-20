# Can the candidate picture identify a restarted blend?

December 20, 2026 · Christi Kennedy · [Shared matcher](https://github.com/groovybits/framealign/tree/4d86476f08d5eec51bcb75e60a303fe0d1d35a11)

**Keep the recovery change out of the matcher.** A full-resolution check separated the three original clean pictures from eleven new false matches. A sweep of additional strengths on the same scenes then exposed six false positives, including an 8% blend that scored lower than the unaltered picture.

## Test

For each proposed pair let R be the difference between the decoded center luma planes. In each stream let M be the difference between its preceding and following luma planes. Measure 2 × |sum(R × M)| / sum(M²) in each stream and keep the larger value. A neighbor mixed into the center tends to leave a directional trace along motion. Swapping inputs preserves the score. Abstain on missing neighbors or motion below 8 luma levels RMS on either side. The score uses all 256 × 144 luma samples. Labels are used only for scoring.

Apply this diagnostic only to new pairs proposed by the [rejected pause experiment](RESTART.md). Preserve the released pairs. The 1.5% cutoff was chosen after inspecting the original failures. The percentage measures motion projection. It does not estimate blend strength. The restarts and clean controls share scenes and encodes. They cannot estimate general accuracy.

| Comparison | Encodes | New valid pairs kept / proposed | New false pairs blocked / proposed |
| --- | ---: | ---: | ---: |
| Original grid | 48 | 3 / 3 | — |
| Original restarts | 24 | 2 / 3 | 11 / 11 |
| Courtyard, weave and sorter | 36 | — | — |
| Changed compression and direction | 36 | — | 1 / 1 |
| Horizontally mirrored restarts | 24 | 1 / 5 | 9 / 9 |
| New 1%, 2%, 3%, 4%, 6% and 8% strengths | 24 | 5 / 8 | 11 / 17 |

A dash means the experiment proposed no pair of that kind. No prior pair was removed. On the original grid this would move 1,624 to 1,627 correct out of 2,624 with the same 402 wrong. On restarts it would move 803 to 805 out of 948 with the same 276 wrong, including 22 already wrong on restarted blends. Across the three other scenes no new pair reached the gate. Testing the picture score separately at the known positions, 21 of 36 clean pictures and 3 of 36 blended pictures passed. A low projection alone cannot prove identity.

At Dials 71, a single 8% contribution from the preceding picture fooled the check. The decoded residual scored 1.345% versus 1.404% for the clean picture. Any upper cutoff that keeps this clean gain would admit this edit. Local motion signals may cancel when summed over the whole picture. This edit changed 23,007 decoded YUV samples in that picture alone. The motion test missed evidence that survived compression.

## Why tightening the cutoff fails

A stricter 0.25% cutoff would retain only Slats 72 from the three original gains. A separate sweep tested fractional blends of 0.4% to 1.8% in either direction at 71 and 72. Three of 80 possible edits were excluded because rounding left the luma unchanged. Of the 77 actual edits the pause rule proposed 39 new true and 40 new false pairs. The stricter cutoff kept one true and five false. A 0.5% contribution from the next picture at Slats 72 changed 2,194 uncompressed luma samples and scored 0.141%, below even the cleanest original gain at 0.178%. No upper threshold on this scalar can rescue any of the three original pairs while rejecting every new false match in this test.

## What compression can erase

A separate equality test regenerates the same edited prefix, then changes one picture in the tail before encoding both versions with x264 at CRF 31. It compares actual 8-bit YUV420 samples at that position, the three luma planes around it and all 80 decoded pictures. The 109 changed variants included one duplicate after integer rounding. Of 108 distinct edited inputs, ten produced a byte-identical center picture and nine produced identical samples throughout the clip. These tests overlap the strength sweeps above. The equality report includes SHA-256 checksums for the raw edited source and both decoded sample arrays.

At Dials 71, blending 0.5% of the next picture changed 60 luma samples before encoding. All 4,423,680 decoded YUV samples in the 80 pictures were identical to the control. Blending 0.5% of the preceding picture changed 56 source luma samples. Its center decoded identically, but 3,697 decoded samples elsewhere differed. Context can help in the second case. It carries no additional information in the first.

At Slats 71 and 72 a 0.309% contribution from the previous picture changed a single luma sample each. The entire decoded sequence was identical in each comparison. All three original targets therefore have a counterexample under a strict pre-encode identity rule. These tiny edits establish a limit on what can be inferred from decoded pictures. They do not explain the 8% failure or typical video accuracy.

We replayed those nine distinct cases and their controls through both builds in both input orders. All nine edits produced the same frame maps as the corresponding controls within each build. At the changed position, bridge.7 matched both versions in two cases and withheld both versions in seven. The pause experiment matched both versions in all nine. The source-level labels remain strict. We give no additional accuracy credit for these cases.

[Equality counts and sample checksums](residual-results/equality.json) · [Map comparisons](residual-results/alias-maps.json) · [Replay code](test_alias_maps.py)

## Reproduce

Use the baseline and isolated pause builds from [the restart instructions](RESTART.md#reproduce) at this revision. Keep their four shell variables. Run from the adapter directory with a fresh output directory. The equality cases depend on the encoder and rounding. The recorded runs used FFmpeg 9.0.1 with libx264 and NumPy 2.5.2.

```sh
set -eu
export RESIDUAL_FF="$FF" RESIDUAL_PAUSE_FF="$PAUSE_FF"
out=$(mktemp -d)
python3 -B test_residual.py "$out/run.json" --baseline "$CLI" --candidate "$PAUSE_CLI"
python3 -B test_vary.py "$CLI" "$PAUSE_CLI" "$out/vary.json"
python3 -B test_limit.py "$CLI" "$PAUSE_CLI" "$out/limit.json"
python3 -B verify_residual.py "$out/run.json" "$out/vary.json" "$out/limit.json"
python3 -B test_alias.py "$out/equality.json"
python3 -B test_alias_maps.py "$out/equality.json" "$CLI" "$PAUSE_CLI" "$out/alias-maps.json"
for name in run vary limit equality alias-maps; do
    cmp "residual-results/$name.json" "$out/$name.json"
done
```

[Projection results](residual-results/run.json) · [Stronger and weaker blends](residual-results/vary.json) · [Fractional edits](residual-results/limit.json) · [Check the recorded totals](verify_residual.py)

Both versions of the standalone CLI and their corresponding Rust-backed FFmpeg filters agreed on the 269 comparisons in both orders. We checked pair indices, timestamps, distances and step counts before applying the Python diagnostic. The diagnostic never modifies either binary. Each comparison uses generated pictures with one lossless input. The projection needs one frame of lookahead and six luma planes for a proposed pair, independent of clip length. The matcher remains a batch prototype.
