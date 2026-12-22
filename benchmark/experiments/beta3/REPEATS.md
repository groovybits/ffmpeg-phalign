# Beta 3 · Recognizing another occurrence inside a gap

Christi Kennedy · Ensomnia Labs · December 21, 2026 · v43 research

[Next result · Testing recurring blends against skipped clean frames in v44](BLENDS.md)

[Shared Rust implementation](https://github.com/groovybits/framealign/blob/1b9ac694ad6f02ef1201c748ac8cc676d6d65c30/regional/repeat_gap.rs) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/66d6b3ec41240292c7f7e47c0fb8de95077dc088) · [Previous measurements](README.md) · [Trace changes and totals](v43.json) · [New edits](v43-edges.jsonl)

## Why a replay can invalidate an earlier match

A delivery can contain the same stretch of pictures twice. Choosing the first occurrence can be useful for timing. Comparing its quality as a unique match would hide the second occurrence. An imbalance of six or more unmatched positions on one side triggers a local search on that side. A second disjoint moving sequence must agree over six pictures, the intervening motion, elapsed time and both neighboring offsets. One pass over the original map prevents a rejection from triggering more searches.

The Rust CLI lists excluded positions in `regional.repeat_gaps`. The rebuilt FFmpeg filter counts these vetoes in `replay_vetoes`. The graph removes the same positions from both outputs. The check applies to the regional file pass before optional cadence recovery. It skips clips longer than 256 frames and searches at most 96 positions in either direction. This is a conservative rule for short comparisons.

## Regression results

| Split | Comparisons | Unique pairs found / eligible | Unique / accepted | Repeats excluded | Correct lost | Accepted blends | Wrong time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Evaluation | 216 | 8,310 / 18,936 (43.88%) | 8,310 / 8,393 (99.01%) | 50 | 0 | 83 | 0 |
| Development | 181 | 8,572 / 15,850 (54.08%) | 8,572 / 8,687 (98.68%) | 42 | 0 | 97 | 18 |

All 397 comparisons ran in both orders in Rust and FFmpeg. Gains in strict precision come entirely from exclusions. There are still 10,626 evaluation misses and 7,278 development misses. The evaluation has 55 empty comparisons among 178 with targets. Eighteen wrong times in the development set remain on reversed field order. Both reserve sources remain sealed. These figures describe the fixed regression cases only.

Measured child CPU seconds across both orders were 104.20 for the evaluation CLI, 85.62 for its graph, 88.75 for the development CLI and 73.54 for its graph. These single local runs include decoding. They do not measure live throughput.

On the fixed evaluation split the previous three timing slips stay excluded. The remaining nonunique accepts were in the replay recipe. The same-deck motion check withheld 24 in Crew, 3 in Foreman, 7 in News and 16 in Portrait Active. They are on-time repeated pictures. No new clean coordinates were recovered.

On 24 additional edits across Bus, Mobile and Akiyo, v43 excluded 104 of 128 nonunique accepts. All 1,900 correct pairs survived. Holds, short or partial repetitions and weak motion remain difficult. The titles are shared with development. These are new edits, not independent broadcasts.

The [eight original Crew controls](../brackets/paired/), 44 quiet controls and 30 file-recovery checks retained their previous decisions. A separate Crew replay demonstration kept 90 unique pairs, excluding both occurrences of the 24 repeated frames. The one-percent Crew blend failure is still open.

## Blends after repeat screening

The [separate exploratory test](weak.json) covers 33 matched-geometry comparisons, one ordinary H.264 encode, one heavily compressed encode and one with periodic 12% mixtures on each of 11 progressive sources. The normalized inputs and v42 maps are pinned. None of these maps changed in v43.

Subtract the registered inputs in 4×4 luma averages. In each of twelve regions compare that residual to the mean movement toward the previous or next picture. Require evidence in at least three regions and look for recurring votes with the same orientation at periods of two through twelve frames. The diagnostic uses accepted coordinates and neighboring samples. The authored edit map is consulted only for scoring. The synthetic blends recur every five frames, so these tests favor periodic methods.

| Required consecutive votes at one spacing | Evaluation blends flagged / 83 | Correct evaluation pairs lost / 908 | Development blends flagged / 97 | Correct development pairs lost / 1,012 |
| --- | ---: | ---: | ---: | ---: |
| Five | 23 | 0 | 40 | 4 |
| Six | 9 | 0 | 30 | 0 |

The five-vote screen fails the retention check. The six-vote rule was examined after seeing these results. Test it on other rates, irregular edits, clean periodic motion, different source windows and encoder structures before changing the matcher. Both are diagnostics. These numbers do not reduce the 83 accepted blends in the actual build.

## Reproduce

From this directory, with the [same prerequisites](README.md#reproduce), first check the stored evidence.

```sh
python3 -IB audit.py
python3 -IB verify.py
python3 -IB candidate.py
python3 -IB weak.py
```

Use V43 for the directory holding the compiled v43 pair linked above. The case trace is stored only when it differs from v42. Every case includes a hash covering the ordered pairs, distances, steps, unscored hint counts and both output digests. The baseline supplies the input clocks and decoded hashes. Reproduction checks every case in both directions. Timing samples and executable hashes vary with the build.

```sh
set -eu
out=$(mktemp -d)
python3 -IB replay.py --cache "$CACHE" --build "$V43" --out "$out/run"
python3 -IB replay_edges.py --cache "$CACHE" --build "$V43" --out "$out/edges.jsonl"
python3 -IB candidate.py --run "$out/run" --edges "$out/edges.jsonl"
cmp v43-edges.jsonl "$out/edges.jsonl"
python3 -IB weak.py --cache "$CACHE" --out "$out/weak.json"
cmp weak.json "$out/weak.json"
# The --v42 argument names the candidate slot in the original controls script.
python3 -IB controls.py --cache "$CACHE" --v41 "$V41" --v42 "$V43" --out "$out/controls.jsonl"
cmp controls.jsonl "$out/controls.jsonl"
```

## A new test rejects the six-vote rule

The apparent safety of six votes did not hold. We applied the rule unchanged to 28 further comparisons. It would have withheld 52 of 346 accepted blends and **22 of 2,708 correct pairs**. Thirteen of the lost pairs were in a heavily compressed Foreman clip with no inserted blends. It caught none of the 64 accepted irregular blends. These losses are counterfactual. No part of this rule runs in v43.

[Per-case maps and rejected proposals](cadence_probe.jsonl) · [Source and scoring](cadence_probe.py)

We took normalized frames 120–239 from Crew, Foreman and Mobile, plus a four-second FFmpeg testsrc2 sequence. The clips use different time windows from the original 120-picture benchmark, but share source families. Each real match ran in both orders through Rust and the FFmpeg graph. We compared the offline proposal on those maps in both directions. Picture numbers start at zero.

| Treatment | Blends flagged / accepted blends | Correct pairs that would be lost / correct |
| --- | ---: | ---: |
| Ordinary AVC with no edits | — | 0 / 475 |
| Heavy AVC with no edits | — | 13 / 255 |
| 12% next frame every fourth picture | 37 / 94 | 5 / 359 |
| 12% previous frame every seventh picture | 7 / 55 | 0 / 409 |
| 12% next frame every ninth picture | 6 / 43 | 0 / 424 |
| 12% next frame at irregular intervals | 0 / 64 | 0 / 401 |
| 1% next frame every fifth picture | 2 / 90 | 4 / 385 |

A repeating residual alone is insufficient evidence of mixing. The next experiment should test whether the direction of the residual distinguishes compression from an injected donor at the center, independently of any spacing. Keep the heavy Foreman example as a required clean control. To verify these observations with the same variables as above, run the following.

```sh
python3 -IB cadence_probe.py
python3 -IB cadence_probe.py --cache "$CACHE" --build "$V43" --out "$out/probe.jsonl"
cmp cadence_probe.jsonl "$out/probe.jsonl"
```
