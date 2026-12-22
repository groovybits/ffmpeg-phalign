# When brightness changes but movement survives

[Fixed 386 comparisons](RESULTS.md) · [Broadcast input tests](BROADCAST.md) · [Per-case ledger](audit-both.json)

On the same 2,160 picture-change targets, the native tools recovered 895 previously missed pairs. Of those, 427 came from overlays, 346 from changing levels and 122 from resizing. On 2,160 compression targets they recovered another 264. Development and evaluation are reported separately. The results apply to this benchmark.

## How a new pair earns its place

Run the native CLI with `--sadd --file-recovery --regional-recovery` or use `framealign=file_recovery=1:regional_recovery=1` in the matching FFmpeg build. The benchmark enables the complete set of checks in [compare.py](../../compare.py). Both call the same Rust implementation.

For a sequence with equal frame counts and consistent clocks, the two static images might still differ in brightness or have a graphic across the bottom. Look for the changing part of the central picture. Compare groups of three frames and require each picture to beat nearby alternatives on both decks. Check the two intervening changes in independent quadrants. Suppress replays and preserve vetoes. Every existing match must agree with this timing. The test can abstain on compression that erases motion or on indistinguishable neighbors.

## Separate controls

These comparisons add no targets to the fixed score. Run from this directory with the pinned builds and [benchmark dependencies](../../README.md).

* [Color timing](ticker.json) covers 34 comparisons. A one-sided color projection plus four interior observations resolved the four errors at physical file boundaries. The 30 compressed controls removed 24 errors. Both directions kept all 1,553 correct pairs across the 34 comparisons. Two incorrect pairs at internal timing changes survived. These are distinct from the physical endpoints.
* [Format selection](format.json) covers 45/45 SDR, PQ and HLG analysis-copy pairs and 30/30 resized pairs. Selecting original pictures by the resulting indices preserved their bytes. Both unknown crops and unknown mattes remain difficult. Automatic matching scored 0/60 on these four examples. Supplying the transforms on the analysis copies restored 60/60. The regional filter receives limited-range 8-bit 4:2:0. See [the separate 16-format matrix](broadcast.json) before assessing higher-depth delivery.
* [Field checks](checks-fields.json) rose from 2,461 to 2,912 accepted correct pairs over 48 windows. The 12 additional repeated-picture traces were unchanged. [Raw ledger](field-checks.jsonl).
* [Edited quality](edited_quality.json) retained 328/328 expected pairs and the VMAF checks. [48 fps](source48.json) retained 47/48 and [transport](transport.json) retained 190/210.

```sh
python3 -IB picture.py
python3 -IB test_picture.py
python3 -IB ticker_edges.py "$BUILD" --baseline "$BETA5" --output ticker-local.json
python3 -IB preservation.py "$BUILD" format-local.json --baseline format.json
python3 -IB broadcast.py "$BUILD/framealign" "$BUILD/ffmpeg" > local-broadcast.json
for test in edited_quality source48 transport
do
    python3 -B "../beta5/$test.py" --baseline "$BETA5" --trial "$BUILD" --out "$test-local.json"
done
```

The [native replay](RESULTS.md#reproduce) validates each output pad against the decoded analysis inputs in addition to checking exact coordinates, timestamps and distances. No source videos are bundled.
