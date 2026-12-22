# Can two reliable neighbors verify a missing frame?

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 diagnostic

**No.** The [previous ticker test](../program/) had 145 misses under two different moving tickers. Exactly 19 were single missing frames between confirmed matches, with no cut between them. Replacing those positions with weak blends showed that the two anchors can still look convincing. On 85 altered positions the current build kept both adjacent matches and left the center open. Filling those holes from timing alone would introduce 85 errors.

## What changed in the experiment

We selected all 19 one-frame holes from six of the eight original comparisons. These are dependent encodes of two titles, Crew and Akiyo, with matching or different horizontal crops. Each encoded candidate omits reference pictures 21–25. At every selected source position within a comparison, we mixed in 1%, 4% or 8% of the previous or following frame, rounded each 8-bit YUV sample, stamped the graphics and encoded the entire delivery again. Each variant uses one direction and strength. The neighbors themselves are unmodified at source. Prediction and quantization can change their decoded values.

For each comparison [run.py](run.py) regenerates the clean stream and requires identical encoded digests and the v36 map. The six checks retained 115 of 258 valid program times with no wrong pairs. The remaining 36 edited deliveries are new stress cases chosen for difficulty. Each has 43 output pictures. Across the set 1,434 have a unique program time and 114 are deliberately blended. A correct time can have different graphics. A match on any altered center counts as wrong, including when the timing is right.

## Paired results

The [v33](prior.json) and [v36](results.json) results each include both input orders and both implementations, counted once per comparison. The CLI and Rust-backed FFmpeg filter agreed on coordinates, distances, jumps, timestamps and original decoded pixels. We recomputed the gold edit map, checked exact sets and confirmed that all extra v36 pairs were attributed to `regional.ticker_added`. Every correct v33 coordinate survived. The new tests expose **nine additional incorrect matches** in the opt-in v36 path. The previous 136 comparisons with zero errors had different inputs.

| Blend | Eligible | v33 correct | v33 wrong / accepted | v36 correct | v36 missed | v36 wrong / accepted | New wrong |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1% | 478 | 53 | 1 / 54 | 232 | 246 | 9 / 241 | 8 |
| 4% | 478 | 53 | 4 / 57 | 227 | 251 | 5 / 232 | 1 |
| 8% | 478 | 54 | 1 / 55 | 223 | 255 | 1 / 224 | 0 |
| All | 1,434 | 160 | 6 / 166 | 682 | 752 | 15 / 697 | 9 |

Of the 531 new acceptances, 522 were correct and nine were blends. All 15 wrong matches fall on deliberately mixed centers. The change in the number accepted makes the aggregate error percentage an inadequate safety check on its own. This is a diagnostic result on targeted content. It does not measure general broadcast performance or change the matcher, native PHAlign or Beta 2.

## Testing a local correction

For each open center with two accepted neighbors, the offline probe knows the fixture geometry and uses the common field of view in the top three quarters. It averages luma over 4×4 blocks in the left and right halves. For each half and each neighbor direction, it projects the candidate-minus-reference residual onto the change in the mean of both decks. The corrected version first subtracts the mean residual of the preceding and following matched pictures. Each vote needs 12 blocks with at least 16 levels of motion and an absolute projection below 2%. All four votes must pass. These are research comparisons only. There is no admission of extra pairs.

| Offline vote | Clean openings supported / 19 | Blended openings supported / 85 |
| --- | ---: | ---: |
| Timing alone | 19 | 85 |
| Center residual | 8 | 10 |
| Subtract neighboring residual | 7 | 8 |

Every false proposal from the two residual tests was at 1%. The local correction still confused weak changes with coding noise. Do not use either rule to fill a gap. Each stored `regions` row in results.json gives the moving block count followed by the raw and corrected projection in parts per million, in left-before, left-after, right-before, right-after order. Missing motion gives a null projection. Signed doses select the previous (negative) or following (positive) source frame.

## When compression erases the difference

One mixed frame in the 114 decoded identically to its clean counterpart. We [isolated that edit](single.py) in the original Akiyo window starting at 96. We mixed 1% of source frame 14 into frame 13 using window-relative indices, then applied the same ticker. Exactly 12 sample values changed in the input to the encoding pipeline. After scaling, cropping, H.264 encoding and muxing, **the complete MPEG-TS files were byte-for-byte identical**. The [control record](single.json) includes both digests and sample counts for all 43 decoded frames. This observation cannot tell us which pipeline stage erased the difference. The edited center was withheld. It does not explain the 15 actual wrong pairs.

A matcher cannot establish which source history produced those identical files by examining the deliveries alone. Preserve the strict source-lineage count and record indistinguishable deliveries separately. Test the remaining errors with independent motion and texture evidence before accepting any more matches.

## Reproduction

Run from this directory. The first command needs only Python 3.11+. To regenerate the media, use the [exact v33 and v36 build pins and prerequisites](../program/#reproduce). Set `PRIOR` and `NEXT` to their respective executable directories and `CACHE` to the [pinned Crew and Akiyo CIF sources](../../sources.json). The scripts read cached sources offline. The assembly FFmpeg version was 9.0.1. Other encoder builds may fail the exact digest comparisons. A 16 GiB reserve plus scratch space is the default. NumPy is required for regeneration.

```sh
set -eu
python3 -IB verify.py
mkdir replay
set -- --build "$NEXT/framealign" "$NEXT/ffmpeg" --cache "$CACHE"
python3 -B run.py "$@" --out replay/results.json
python3 -B prior.py "$@" --prior "$PRIOR/framealign" "$PRIOR/ffmpeg" \
    --results replay/results.json --out replay/prior.json
python3 -B single.py --ffmpeg "$NEXT/ffmpeg" --cache "$CACHE" --out replay/single.json
python3 -IB verify.py replay
for item in results prior single
do
    cmp "$item.json" "replay/$item.json"
done
```
