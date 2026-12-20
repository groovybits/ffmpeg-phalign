# When three missing pictures look like one

December 20, 2026 · [Rust timing diagnostic](compound_probe.rs) · [Generator](test_compound.py) · [Records](compound-records.jsonl) · [Totals](compound-totals.json) · [Verifier](verify_compound.py)

In Plotter at H.264 CRF 28, the output follows source 39 with 43, 44, 44, 44, 45. The one-frame duration difference hid three deleted pictures and two extra copies. The [single-cut test](CUT-BOUNDARY.md) withheld that answer. The new diagnostic located the missing run at 40–42 and all three plays of 44 at output indices 41–43.

## Results

Each row counts the forward order once. A correct deletion requires the right side, index and length. A compound answer also requires the correct repeated source, first output position and extra copy count. The verifier reconstructs the entire source order.

| Test group | Deletion events | Earlier right / wrong | Revised right / wrong | Both edits located | Still open |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous tests, 200 comparisons | 992 | 122 / 0 | 135 / 0 | 13 of 32 | 857 |
| Development, 40 comparisons | 36 | 10 / 3 | 16 / 0 | 6 of 16 | 20 |
| Held-out scene, 20 comparisons | 18 | 5 / 1 | 8 / 0 | 3 of 8 | 10 |
| Total | 1,046 | 137 / 4 | 159 / 0 | 22 of 56 | 887 |

No previously correct event was lost. The held-out scene uses a new motion pattern with the same edit recipes and two quality levels. It was generated after fixing the pause check. This small sample cannot establish reliability in service. The new method still misses 34 of 56 compound edits. Eighteen lacked an eligible window covering both edits, and 16 had a window but insufficient agreement or evidence.

Exact matches are unchanged. On the 60 new tests the shared Rust matcher missed 1,365 of 4,620 eligible pairs, with 21 off-map among 3,276 emitted. Native PHAlign at window 32 with SADD missed 2,431, with 17 off-map among 2,206. The previous 200 maps still miss 6,681 of 14,312, with 80 off-map among 7,711. The timing hypotheses cannot add pictures to a quality score.

## Method

1. Use adjacent observed matches at most 32 intervals apart. Only unequal spans are considered. Reverse the inputs to check symmetry. Relabel the longer side as the candidate source. Preserve direct answers where the shorter side spans a single interval.
2. Review previously suggested single cuts for a pause. A quiet transition averages at most 0.25 code values of clipped absolute difference over 32 × 32 Y, Cb and Cr samples. Check for a quiet step beside an active jump on the shorter side or enough quiet steps across the omitted run on the longer side. Require measurable motion. Withdraw suspect timing before trying a replacement. A true slow change can look like a pause.
3. In unresolved windows, compare each possible simple cut with a longer cut plus one hold of one to four extra copies, in either order. Cache picture and transition costs. Require luma, combined chroma and the change in luma to select the same unique path. A tie leaves the event open.
4. Require both boundary pictures to beat every skipped picture on samples that changed. Every copy must beat the neighboring source pictures. This screen removed one erroneous proposal on a reversal and rejected four correct proposals across the three groups. A hold touching an anchor has insufficient support.

The solver uses at most 33 thumbnails on each side with a bounded cost table. It depends on previously aligned endpoints. Equal net durations, a longer hold than deletion, multiple holds, long anchor droughts and frame-rate conversion require separate checks.

## Reproduce

For an arithmetic and edit-map check, run from this directory with Python 3.10 or newer.

```sh
python3 -B verify_compound.py compound-records.jsonl > checked.json
cmp compound-totals.json checked.json
```

For the full experiment follow [the bridge.8 build](BRIDGE.md#reproduce-the-build). Set FF to the patched executable. Use Python with NumPy, FFmpeg with libx264 and ffprobe. The recorded runs used FFmpeg 9.0.1. Encoder differences can change the maps.

```sh
set -eu
out=$(mktemp -d)
rustc --edition 2021 -O --test compound_probe.rs -o "$out/tests"
"$out/tests"
rustc --edition 2021 -O cut_boundary.rs -o "$out/single"
rustc --edition 2021 -O compound_probe.rs -o "$out/compound"
python3 -B test_compound.py ../framealign-core/target/release/framealign "$FF" \
    "$out/single" "$out/compound" > "$out/results.jsonl"
python3 -B verify_compound.py "$out/results.jsonl" > "$out/totals.json"
cmp compound-records.jsonl "$out/results.jsonl"
cmp compound-totals.json "$out/totals.json"
```

The first 200 rows index [previous maps](cut-boundary.jsonl) from zero. The harness rebuilds the 61 historical comparisons with eligible windows and checks the original timestamps and maps. All 60 new comparisons run both orders through the CLI, the Rust-backed FFmpeg filter and native PHAlign. The shared paths must agree on indices, distances, original timestamps and step counts. Each proposal lists source side, first missing index, run length, held source, first play, extra copies and a final evidence flag. Only flag 1 enters the timing result. Withdrawn triples identify earlier single-cut suggestions.
