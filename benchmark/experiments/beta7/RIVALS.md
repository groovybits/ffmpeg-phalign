# Can the closest picture still be wrong?

Christi Kennedy · Ensomnia Labs · Beta 7 diagnostic · December 22, 2026

**Yes.** A compressed picture can be closer to the right timestamp than to every nearby alternative and still contain a small edit. On a generated example, the brightness plane at the edited frame decoded identically to the original delivery. Only 45 red chroma samples changed. We kept every proposed addition out of the matcher.

## Why short gaps stay open

We started from the [original timing screen](HOLES.md) on the [fixed native replay](https://github.com/groovybits/videobench/blob/0492e9c081860da153013499268c1313ba013fbb/tests/suite/BETA7.md#fixed-replay). This analysis uses only its progressive edits and compression cases with a timing proposal. Both native interfaces produced the same maps in both orders. Each coordinate counts once. The 425 proposed positions below were all eligible clean misses. A run of one to four missing frames had to fit between existing matches and pass the clock and alternating index checks first. This selection measures how much useful information remains in those gaps. It cannot measure safety against changed frames.

[Development evidence](votes-dev.json) · [Evaluation evidence](votes-eval.json) · [Independent checks](votes.cjs) · [Fixture reconstruction](vote-audit.py)

| What blocked the picture test | Development, 128 positions in 21 cases | Evaluation, 297 positions in 30 cases |
| --- | ---: | ---: |
| Fewer than two strong regional votes | 123 | 267 |
| Strong contrary vote | 8 | 7 |
| Large local error | 41 | 32 |
| Nearby alternative within twice the whole-picture squared error | 127 | 285 |
| Local change compared with both anchors | 12 | 9 |
| Passed every check | 0 | 12 |

These reasons overlap. We measured them even after the first failure. In order of first rejection, weak regions blocked 123 and 267, local error blocked 4 and 1, and the nearby alternative blocked 1 and 17. Looking only at the first failure understates how often a nearby frame also looks plausible. Finding another picture inside the error limit does not establish a repeated frame. Compression error can be larger than the motion.

## Ranking against the neighbors

The [Rust diagnostic](rival.rs) uses 4×4 sums of decoded luma, plus chroma with half the amplitude. For every candidate, replace either side with each alternative up to 16 frames away. If the original error vector is r, and that replacement adds d, the change in squared error is **‖d‖² + 2r·d**. The overall error term cancels. A positive value means the proposed frame wins. A tie fails.

We then subtract each nearby measured error from r, one at a time, and require the candidate to keep winning. We take up to four accepted anchors on each side at the same frame offset, stopping at a different offset or 16 frames. At least four in total and one on each side must be available. A proposal can never support another. The square check rejects an unusual signed error in an 8×8 area relative to the anchors. The line check looks for a consistent horizontal or vertical error over eight luma or four chroma samples against both closest anchors. Both orders must agree.

[Development ranks](rival-dev.json) · [Evaluation ranks](rival-eval.json)

| Picture test | Development edits / 63 | Development compression / 65 | Evaluation edits / 208 | Evaluation compression / 89 |
| --- | ---: | ---: | ---: | ---: |
| Alternative must cost more than twice as much, YUV | 3 | 2 | 19 | 3 |
| Strict nearest in both directions, YUV | 41 | 53 | 124 | 54 |
| Still nearest under each anchor correction | 23 | 9 | 78 | 22 |
| Also passes square check | 23 | 4 | 78 | 17 |
| Also passes line check | 17 | 3 | 55 | 9 |

The first row is a comparison on the same YUV grid. The original regional test used full-resolution RGB. The remaining rows are successive checks. The square rule retained 95 evaluation candidates including 11 of the earlier 12. Adding the line rule retained 64, including 9 of the earlier 12, and removed seven of 27 development candidates. **These are competing hypotheses.** Fifty of the 64 came from one quiet landscape source. There was no gain or loss in the accepted replay.

## Small color changes

We reran [24 previously generated deliveries](PIXELS.md) with three kinds of change at eight real holes. [The control probe](rival-probe.cjs) gets the two first-pass maps, clocks and decoded planes before the scorer sees changed coordinates. The native path checks the CLI and filter together. The web path uses the packaged thumbnail and WebAssembly code on FFmpeg-decoded RGBA. It excludes actual browser capture. Both paths used the same decoded YUV for this experimental second pass.

| 24 controls | Rust CLI and FFmpeg, each | Web thumbnail path |
| --- | ---: | ---: |
| Existing wrong / all returned | 8 / 1,025 | 10 / 1,117 |
| Additional timing proposals, right / wrong | 239 / 11 | 163 / 12 |
| After anchor corrections and square check, right / wrong | 99 / 2 | 62 / 2 |
| After line check, right / wrong | 0 / 0 | 0 / 0 |

The two extra wrong answers were the same shade and tint at source frame 22. Both had a strong lead over other timestamps. We designed the line check after seeing these errors. **It rejected every good proposal too.** Removing all answers cannot establish a useful fix.

For the tint, we independently reproduced the clean and modified file digests. At frame 22, no Y or Cb sample changed anywhere between those deliveries. Of the 45 changed Cr samples, 29 were inside the 16×12 rectangle and the peak difference there was 18 code values. For the shade, 143 Y, three Cb and 97 Cr samples changed in that frame. An exact luma check would miss the tint. Other frames can also change after re-encoding.

[24 probe results](rival-controls.json) · [Reconstruction](point22.cjs) · [Decoded sample counts](point22.json)

## Edits near accepted frames

For each of the 14 development cases with a surviving square proposal, we selected the first such position **before** the line test. We changed one 16×12 patch at a deterministic location in the input, then repeated the original encode. Each site got four separate changes toward midrange, three in Y and one in Cr. Those are code values applied before encoding. They are not estimates of visibility. These trials share sources, sites and neighbors.

[Fixed-anchor control](rival-edits.py) · [56 edited deliveries](rival-edits.json) · [First-pass audit](rival-actual.py) · [Actual decisions](rival-actual.json)

With the original anchor coordinates held fixed and new pixels throughout, the square check offered eight altered frames. All eight followed six-code luma changes. Two such encodes erased the change completely from the decoded delivery. The line check rejected three of the eight, including both erased cases, leaving five wrong proposals with measured sample changes in the edited area. Eleven of 14 original clean sites passed the line check.

We also checked the full first pass with the actual delivered pictures. Each changed delivery ran through both native tools, both orders. We verified indices, times, distances, step counts, hints and every returned YUV byte on both FFmpeg outputs. For two completely unchanged decoded deliveries, we reused the verified original maps after checking decoded SHA-256 and PTS. The 10-bit recipe uses the benchmark's common 8-bit staging. This is not a native high-bit-depth result.

| Input change, 14 trials each | Trials losing pairs | Prior clean pairs lost | Other clean pairs gained | Lost pairs reachable by timing | Of those, passed square / line |
| --- | ---: | ---: | ---: | ---: | ---: |
| Y by 6 | 3 | 7 | 10 | 7 | 2 / 0 |
| Y by 18 | 8 | 12 | 11 | 11 | 6 / 3 |
| Cr by 17 | 0 | 0 | 0 | 0 | 0 / 0 |
| Y by 56 | 11 | 26 | 11 | 25 | 19 / 15 |
| Total | 22 | 45 | 32 | 43 | 27 / 18 |

The two tools each returned **3,899 correct of 5,784 eligible, zero wrong** on these 56 separate stress trials. The clean counterparts returned 3,912 on the same eligible coordinates. Each altered site was already unanswered in the original. Losses and gains here measure sensitivity to a changed input with the **same** software. Twenty-two losses preceded the change and 23 followed it. All were within 16 delivery positions. The 43 reachable neighbors matter because there are two different questions. Can we recover nearby original frames? Can we keep the altered frame itself out?

With these actual first passes, the square screen proposed 66 additional right and eight wrong across **all** open positions. The line screen kept 41 right and five wrong. Only 18 of the 41 were among the 45 losses. We accepted none.

## Challenge the survivors

A tempting extra restriction was to require a twofold YUV lead **as well as** both patch tests and the anchor corrections. On those same 56 trials it offered five right and zero wrong. On the selected clean development and evaluation pools it retained just two and 13, respectively. Nine of those 13 overlapped the original 12. This was a post hoc rule, so we challenged **both** of its surviving development positions directly.

[Second control generator](rival-strict.py) · [16 new trials](rival-strict.json)

At each position a second deterministic 16×12 patch changed Y by ±4 and ±6, Cb by ±6 and Cr by ±6, one at a time. Every re-encode changed decoded samples inside the rectangle. The actual Rust and FFmpeg first passes again agreed in both orders, 1,056 correct out of 1,792 eligible, zero wrong, zero lost and zero gained compared with the original anchors. The more restrictive rule proposed **six wrong additional pairs and zero right**. All six came from one position in the same Akiyo drop test. Both signs of the smaller luma change and both signs of both chroma changes passed. Selecting the controls at the sites a rule would actually add changed the conclusion.

A separate high-margin variant requires the corrected lead to exceed half the energy of each alternative's displacement. With both patch checks it retained 19 evaluation positions but **no development position**. No new decision rule is ready to ship. These deliberate interventions are safety checks, not an estimate of how often such edits occur.

## Did the missing picture itself change?

[Decoded comparisons](rival-neighbors.json) · [Measurement script](rival-neighbors.py)

Of those 45 lost matches, **26 had exactly the same decoded bytes on all three planes as before the edit**. Their 32×32 thumbnails were also identical. The 26 include 18 preceding and eight following the edit. Twenty were immediately adjacent. These are 18 distinct case and coordinate combinations across two development sources, with repeated trials. The other 19 lost frames had some pixel changes from re-encoding. Same pixels and timestamps at one position do not guarantee that the surrounding sequence will produce the same decision.

We made a second delivery for each of the 16 affected trials. We took the original decoded delivery, substituted **only the one edited frame** from the changed decode, verified that exactly one position differed and losslessly staged both inputs with their original timestamps. The Rust CLI and FFmpeg filter reproduced **all 26 losses at the same coordinates** in both orders. They returned 1,068 of 1,788 eligible pairs with zero wrong. Three other pairs appeared. The 26 losses include every one of the 20 adjacent misses.

For example, in the Akiyo AVC case the unmodified reference and delivery matched at frame 11. Substituting only delivery frame 12 removed that match for all three tested luma amplitudes. Frame 11 itself was byte-identical. That isolates a dependency on surrounding pictures in this test. It does not identify which stage changed the decision or imply that every unanswered position should be filled.

[Single-picture substitution script](rival-isolate.py) · [All isolated results](rival-isolate.json) · [Count checks](rival-tally.py)

The next useful comparison is the first point where the matcher treats frame 11 differently on these two inputs. Check the initial search, region votes, continuity tests and final admission separately. Require any change to keep the edited frame out, preserve every previously accepted pair and survive independent controls.

## Reproduce

Start in this directory with Python 3.11 or later and the [benchmark dependencies and verified non-reserve cache](../../RUNS.md). Use Rust 1.100.1, Node 24, FFmpeg and FFprobe 9.0.1 for fixture assembly. Set absolute paths for CACHE, BUILD, PLAYER and out as in the [previous reproduction](PIXELS.md#reproduce). BUILD contains the [pinned Beta 7 preview tools](https://github.com/groovybits/videobench/blob/0492e9c081860da153013499268c1313ba013fbb/tests/suite/BETA7.md). The 24 generated controls also need the previous maps.json and pixel-bridge. The first block checks the saved counts without source footage, the player or the two native binaries.

```sh
set -eu
: "${out:?Set out to a scratch directory}"
mkdir -p "$out"
rustc --edition=2021 -O clock-pool.rs -o "$out/clock-pool"
rustc --edition=2021 -O -Dwarnings rival.rs -o "$out/rival"
rustc --edition=2021 --test -Dwarnings rival.rs -o "$out/rival-tests"
"$out/rival-tests"
node --test votes.test.cjs hole-review.test.cjs
python3 -IB rival-tally.py "$out/clock-pool"
```

For fresh measurements use empty checkpoint directories. The scripts bind checkpoints to the diagnostic, input evidence and tool digests. They stop on incompatible cached data. The chosen cases are regenerated one at a time. The decoded hashes, presentation times, source lineages and input orders must agree. Use the standard benchmark disk allowance for source preparation and replay. The smaller intervention check stages two lossless 256×144 excerpts and both output pins in a temporary directory, with a 32 MiB media budget and a 64 MiB free-space guard above the 16 GiB floor. No source media belong in the repository.

```sh
set -eu
for split in development evaluation
do
    case "$split" in
        development) suffix=dev ;;
        evaluation) suffix=eval ;;
    esac
    python3 -IB vote-audit.py "$out/clock-pool" --cache "$CACHE" --split "$split" \
        --checkpoints "$out/$suffix-votes" --verify "votes-$suffix.json"
    python3 -IB vote-audit.py "$out/clock-pool" --cache "$CACHE" --split "$split" \
        --rival "$out/rival" --checkpoints "$out/$suffix-ranks" --verify "rival-$suffix.json"
done
node pixel-challenge.cjs "$PLAYER" "$BUILD" "$out/pixel-bridge" "$out/maps.json" \
    counter-results.json "$out/clock-pool" "$out/rival" > "$out/controls.json"
node point22.cjs point22.json
python3 -IB rival-tally.py "$out/clock-pool" --controls "$out/controls.json"
python3 -IB rival-edits.py "$out/clock-pool" "$out/rival" --cache "$CACHE" \
    --checkpoints "$out/patches" --verify rival-edits.json
for test in actual strict
do
    python3 -IB "rival-$test.py" "$out/clock-pool" "$out/rival" "$BUILD" --cache "$CACHE" \
        --checkpoints "$out/$test" --verify "rival-$test.json"
done
python3 -IB rival-neighbors.py "$out/clock-pool" "$BUILD/ffmpeg" --cache "$CACHE" \
    --checkpoints "$out/neighbors" --verify rival-neighbors.json
python3 -IB rival-isolate.py "$out/clock-pool" "$BUILD" --cache "$CACHE" \
    --checkpoints "$out/isolate" --verify rival-isolate.json
```

Rows in the rank files follow the sorted clock proposals per case. Each gives the anchor count, twofold lead, strict nearest, corrected nearest, half-energy margin, square veto and line veto mask (Y 1, Cb 2, Cr 4). Control rows prepend the two zero-based frame indices. Neighbor rows give both indices, signed distance from the change, full-resolution count and peak of changed samples, thumbnail gray and chroma counts and thumbnail peak. Every extra proposal stays separate from all accepted coordinates. The offline drivers use bounded excerpts. They do not establish live performance, physical phone behavior or general video accuracy.
