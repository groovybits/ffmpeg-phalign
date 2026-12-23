# Why a correct field can still be impossible to emit

Christi Kennedy · Ensomnia Labs · Beta 7 research · December 22, 2026

A reversed field order can turn pictures **0, 1, 2, 3** into **1, 0, 3, 2**. Matching picture 0 to position 1 and picture 1 to position 0 would put one output in reverse order for that pair. The current [Rust map](https://github.com/groovybits/framealign/blob/6117138ec8f0f28098c8e4709f9ea8c7b0402038/align.rs#L220-L224) requires both indices to increase. The [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/blob/e2ae64e5d813fe0414226bdd9781489e6b5f55ad/vf_framealign.c#L384-L392) explicitly rejects a crossing.

## The limit of two forward outputs

On the fixed evaluation set, **780 of the 7,679 current misses are unavoidable with that output rule**, even with perfect knowledge of the pictures. Those positions stay in the denominator. This does not mean a particular member of a pair is impossible to recognize. At most one of each two can appear in a forward map. A separate report could record both original coordinates. Emitting both as synchronized video would require buffering and reordering one input, defining output timestamps and preserving the original times for diagnosis.

| Fixed split | All eligible | Current correct | Largest ordered map | Blocked by order | Still possible in principle |
| --- | ---: | ---: | ---: | ---: | ---: |
| Evaluation, 210 cases | 18,354 | 10,675 | 17,574 (95.75%) | 780 | 6,899 |
| Development, 176 cases | 15,365 | 9,737 | 14,705 (95.70%) | 660 | 4,968 |

The [order audit](order-bound.py) finds a longest strictly increasing sequence of candidate positions after sorting by reference index. Every eligible index occurs at most once per deck. We checked both directions, then removed every point that would cross an existing match. Keeping all existing matches left the same upper bound. Only wrong-field-order deliveries had crossings. Each has 60 independent reversals, so selecting every other source position reaches the bound. [Exhaustive enumeration](field-controls.py) also checked 1,798 combinations of small permutations and fixed matches.

The 13 reversed evaluation cases account for **1,495 of 2,859 field misses**. They returned 65 of 1,560 positions. At most 715 more could fit in order. Development returned four of 1,320 in 11 cases, leaving room for 656 additional ordered pairs. The [existing alternating motion check](https://github.com/groovybits/framealign/blob/6117138ec8f0f28098c8e4709f9ea8c7b0402038/regional/field_order.rs) can withhold a suspicious lock. It does not reorder output.

## Measuring an adjacent reversal

The [detector](field-swap.py) compares actual luma samples within two positions in each direction. Both crossed matches must independently minimize the sum of absolute differences, with no tie, in the full frame and at least two regions of a 3×3 grid. The grid cells must be separated by at least two horizontal plus vertical steps. Three consecutive swaps must meet those requirements. Either starting phase can qualify. Each accepted run yields a diagnostic list with both original coordinates. Only the member with the lower whole-picture error can become an ordered proposal, provided it preserves every existing match.

We used the [fixed ledger](../beta6/RESULTS.md) reproduced by the [Beta 7 preview](https://github.com/groovybits/videobench/blob/0492e9c081860da153013499268c1313ba013fbb/tests/suite/BETA7.md#fixed-replay). The probe requires equal lengths of 6 to 300 pictures and at most 1 ms disagreement in elapsed times at every index. Exactly 182 of 386 cases qualified. The other 204 had no detector run. All 24 wrong-order cases qualified. None of the 158 other qualifying comparisons triggered even one swap. These are known examples with repeated sources. The fixed test labels were used only for scoring.

| Stage | Evaluation | Development |
| --- | ---: | ---: |
| Reversed cases with runs | 9 / 13 | 9 / 11 |
| Crossed coordinates in those runs, including earlier matches | 776 | 798 |
| Already accepted within those coordinates | 62 | 4 |
| New proposals that fit in order | 326 | 395 |
| Retained after two Rust checks and duplicate and chroma checks | 229 | 249 |
| With three completely supported swaps | 185 | 222 |
| Remaining after the five-pair luma screen | 116 | 176 |

The [second pass](field-review.py) exchanges only the supported positions in memory, first on one deck and then on the other. It keeps the presentation clocks at their original slots. Each pass runs the instrumented preview Rust core in both input orders. Both passes must return a match after mapping back to the original coordinates. Exact repeated YUV pictures and mean differences above 14 levels in either chroma plane disqualify a proposal. These are offline checks on bounded excerpts. The [five-pair luma screen](field-screen.py) then requires both members of all three adjacent swaps to survive. It compares patch history in each deck's order using the [prior Rust probe](IDENTITY.md).

Every remaining proposal in these stages had a correct coordinate on the fixed cases. No existing pair was removed. **None of these proposals count as new matches.** We used previously verified CLI and filter maps as fixed inputs. The new detector and reordered review have not run as a released CLI or FFmpeg filter. The experiment left the original timestamps, both production output streams and all release scores untouched.

## Where correct timing still fails

We checked generated sequences separately. A full-frame chroma change, unrelated backgrounds with a shared moving strip, exact repeats and a second copy with a one-level chroma shift all fooled the first timing pass. The two Rust passes withheld those examples. They still suggested pairing frame 8 with position 9 after we deliberately altered the center. The luma screen caught a 16×12 change of six code values. It missed an 8×8 change of six, a 16×12 stripe alternating by six, and a local 17-level change on either chroma plane. The four failures are variations at one position.

### Why the stricter check also fails

We applied the earlier [three-plane Rust history checks](HISTORY.md#comparing-like-with-like) to the same centers with complete context, without changing their limits. For both ways of ordering the six pictures we measured patch error, frequency components, pixel counts and line streaks, then repeated the measurement with the decks exchanged. Rust and NumPy agreed on directional counts throughout and on the patch values in the first window of every tested case.

The combined check withheld all five altered centers and kept the four supported clean proposals on the generated positive. It also withheld **all 185 evaluation and 222 development opportunities** on the actual encoded field cases. Even the line check alone spared only seven development positions and no evaluation positions. A clean deinterlaced picture can have substantial local error.

We ruled out both automatic rejection rules. The next test should distinguish error concentrated at a new location from widespread reconstruction error on the same plane. It must keep a measurable number of clean proposals, withhold the edited positions and leave the original map untouched. Any change to the shared matcher still needs the real Rust CLI and FFmpeg checks in both directions and a complete replay.

## Reproduce

Run these checks from this directory. They use the saved evidence and generated arrays only. Use Python with NumPy.

```sh
set -eu
python3 -IB order-bound.py
python3 -IB field-controls.py
python3 -IB field-audit.py
python3 -IB field-history.py
```

For regeneration, use the [pinned core, fixture tools and offline cache](HISTORY.md#reproduce) and an empty output directory with absolute paths. The cache contains the 13 original development and evaluation sources. The scripts pipe each case through FFmpeg in memory. The first three generators below compare all stages with their saved results. The last checks the Rust patch and line measurements. Remove each final verification argument and its path to generate that stage's JSON. Use a fresh checkpoint directory when code or inputs change.

```sh
set -eu
out=$(mktemp -d)
python3 -IB stage-build.py "$CORE" "$out/base"
rustc --edition=2021 -O identity.rs -o "$out/identity"
rustc --edition=2021 -O history.rs -o "$out/history"
python3 -IB field-swap.py --cache "$CACHE" --checkpoints "$out/runs" --verify field-swap.json
set -- --cache "$CACHE" --ffmpeg "$BUILD/ffmpeg" --baseline "$out/base"
python3 -IB field-review.py "$@" --checkpoints "$out/checks" --verify field-review.json
python3 -IB field-screen.py "$@" --sensor "$out/identity" --checkpoints "$out/luma" --verify field-screen.json
python3 -IB field-history.py --history "$out/history" --cache "$CACHE" --checkpoints "$out/planes" --verify field-history.json
```

* [Initial evidence](field-swap.json) stores the start of each potential swap, row-major region bitmask and two whole-frame sums of absolute differences. Empty cases remain visible.
* The [record of two Rust passes](field-review.json) stores map digests, the intersection of remapped confirmations and the ordered proposals. [The audit](field-audit.py) checks every earlier pair, the truth labels and the supported neighborhoods.
* [Luma measurements](field-screen.json) store each fully supported proposal and both patch scores. [Three-plane results](field-history.json) store peak vectors and line counts for both chronological orders. [The final check](field-history.py) uses unchanged rules from [the earlier probe](history-rust.py).
* [Independent controls](field-controls.py) check a slow direct search against the five-diagonal implementation, both starting phases, held pictures, ties, clock changes, preserved locks and short runs. New synthetic checks stay separate from the 386 comparisons.
