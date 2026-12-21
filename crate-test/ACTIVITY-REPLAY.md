# Can perceptual activity identify an ambiguous replay?

Christi Kennedy · Ensomnia Labs · December 21, 2026

The [activity graph experiment](https://github.com/groovybits/videobench/blob/ee96a1165a094419256fb79956071226ccea6d84/tests/matcher/ACTIVITY.md) found small movements that a single picture hash missed. Here we tested a separate question. When the same bits change again in the same order, can we tell whether an additional pair proposed by the matcher is a replay?

**The existing six-picture pixel check was more selective.** Applied to additional proposals alone, it flagged all 11 ambiguous additions on the [Beta 1 material](BETA-AV.md) and all 17 on ten new comparisons. It flagged zero uniquely correct additions on either set. The four-picture activity check also found all of those ambiguous additions, but the regional version flagged 24 valid additions on the new clips. Those 24 were all from two takes distinguished by a small identifier.

## Additional proposals only

The rows below use the video and sound search. The first number is the count of ambiguous proposals flagged. The second is the count of **correct proposals that would be lost** by withholding every flagged proposal.

| Within-stream evidence | Beta 1 out of 11 ambiguous / 144 correct | New out of 17 ambiguous / 69 correct |
|---|---:|---:|
| Whole-frame bit changes | 11 / 0 | 17 / 15 |
| 3×3 regional bit changes | 11 / 0 | 17 / 24 |
| Either activity test | 11 / 0 | 17 / 24 |
| Earlier pixel check | 11 / 0 | 17 / 0 |

All 21 unique gains from redirecting the second slot using audio survived every check on Beta 1. The new clips did not redirect any audio slots. Both orders agreed on the maps. Beta 1 used 963 primary and 915 secondary slots including 74 redirections. The new set used 541 and 537. Each search used the same two-slot budget. Higher motion, different window lengths and different visual evidence can all affect the comparison.

## What stays unresolved

* The existing Beta 1 map still includes 17 altered and 12 ambiguous pairs. The pixel check warns on seven of those ambiguous pairs and the combined activity tests on seven. Together they warn on 11 but also one unique pair. Neither identifies the altered pictures. On the new set, the activity tests warn on seven of 20 existing ambiguous pairs and 22 correct ones. The pixel check warns on none of the 20. The five-frame insertion is shorter than its six-frame window.
* A hold or near-still image can produce little activity. Conversely, two different takes can have the same motion. Before withholding a match, test for persistent local differences between the two occurrences, especially when the movement overlaps but a mark is present in only one take.
* These are synthetic comparisons with repeated use of the same sources. The 11 Beta 1 additions come from one replay and the 17 new ones from two edits in one family. This follow-up uses an existing diagnostic. It changes no installed matcher, release, live behavior or quality score.

## Counts before warning review

“Correct” counts unique common source positions. Misses are measured against those eligible positions. Altered, ambiguous and wrong-time counts are separate categories among the returned pairs. A correct source ID appearing twice in the edited clip is ambiguous. Both orders count once.

| Material | Search | Correct / eligible | Missed | Returned | Altered | Ambiguous | Wrong time |
|---|---|---:|---:|---:|---:|---:|---:|
| Beta 1 | Native phalign | 1,089 / 1,888 | 799 | 1,100 | 10 | 1 | 0 |
| Beta 1 | Rust CLI and framealign | 1,527 / 1,888 | 361 | 1,556 | 17 | 12 | 0 |
| Beta 1 | With picture proposals | 1,650 / 1,888 | 238 | 1,690 | 17 | 23 | 0 |
| Beta 1 | With sound-assisted proposals | 1,671 / 1,888 | 217 | 1,711 | 17 | 23 | 0 |
| New | Native phalign | 419 / 854 | 435 | 426 | 0 | 7 | 0 |
| New | Rust CLI and framealign | 621 / 854 | 233 | 641 | 0 | 20 | 0 |
| New | Either proposal search | 690 / 854 | 164 | 727 | 0 | 37 | 0 |

The native reference uses a 32-picture window and SADD. The released Rust comparison uses explicit relock and the same enhanced checks as the earlier two-slot study. The extra proposals are diagnostic. These profiles have different search and buffering limits.

The [new fixtures](activity_cases.py) use a moving marker against a fixed or moving background with temporal luma noise. Each scene has a clean control, repeated inserts of five, six and twelve frames, and a similar take. The similar take reuses twelve pictures with a bright 10×10 square added to distinguish the later occurrence in both streams. Each source identity stays unique in that test. Both encodes use single-threaded H.264 veryfast, CRF 20 and 33, with synthetic PCM. We recorded the [new input digest](activity_cases.sha256) locally before evaluation.

## What changed

For each decoded picture, compute a whole-frame mean64 hash and nine more on a 3×3 grid. FFmpeg scales the luma to 32×32 and 96×96 with area averaging. For each hash, keep the identity and direction of each bit that changed from the previous picture. Two identical distances can reflect changes in different places or opposite directions.

Compare four-picture windows within the same stream at lags 4–96. A warning requires a mean distance of at most six bits per comparable hash at each picture. Each of the three transitions needs at least one bit changing in the same direction at the same location in both occurrences. Twice the number of shared directional flips must reach half the sum of both flip counts. Ignore invalid hashes. Run the test separately for the whole picture and the grid. Mark both windows if either test flags one. A nearby match can therefore warn on a boundary picture too.

The [Rust diagnostic](activity_replay.rs) keeps at most 100 descriptors of ten optional hashes. The oldest occurrence may wait up to 99 frame intervals for a warning. The Python evaluation buffers complete clips. It uses no new cross-stream candidate slots. This is an offline measurement, with additional scaling, hashing and within-stream comparisons.

[The earlier screen](REPEATS.md) uses six pictures and signed changes in luma tiles with a chroma check. We compare the raw motion96 flags from that scan in isolation. We do not apply the later anchor or detail restoration stages. Both screens warn if either endpoint is marked. We audit released matches and experimental additions separately and leave the release map untouched.

## Reproduce

Use the pinned [Beta 1 source builds](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.1/RELEASE.md#repeat-the-tests) and the analysis scripts in this directory. Set CORE to the FrameAlign source directory, FILTER to the patched FFmpeg filter source directory, CLI and FF to the full paths of the built programs. Use Python 3.10+, NumPy, Rust and a general FFmpeg with libx264 on PATH. Run from crate-test with assertions enabled.

    set -eu
    scratch=$(mktemp -d)
    rustc -O --edition 2021 --crate-type rlib --crate-name mean64 "$CORE/mean64.rs" -o "$scratch/libmean64.rlib"
    rustc --edition 2021 --test --extern mean64="$scratch/libmean64.rlib" activity_replay.rs -o "$scratch/tests"
    "$scratch/tests"
    rustc -O --edition 2021 --extern mean64="$scratch/libmean64.rlib" activity_replay.rs -o "$scratch/probe"
    rustc -O --edition 2021 repeat_scan.rs -o "$scratch/old"
    python3 -B activity_eval.py "$FILTER" "$CLI" "$FF" "$scratch/probe" "$scratch/old" > "$scratch/frozen.json"
    python3 -B activity_eval.py "$FILTER" "$CLI" "$FF" "$scratch/probe" "$scratch/old" --fresh > "$scratch/fresh.json"
    echo "$scratch"

The evaluator checks both fixture digests, the actual PCM, presentation clocks, CLI and filter pair maps, distances, step metadata, timing hints and decoded YUV output. It measures the two input orders independently. Each unique picture is counted once. The native PHAlign reference runs independently in each direction. See the JSON summary and per-case counts. Encoding and scaling differences can change the results.
