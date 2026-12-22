# Check later interlaced clips

These 60 checks use different excerpts from six familiar sources. They are outside the [fixed comparison score](RESULTS.md). Across the 48 controls with known picture times, the new build returned 2,461 correct pairs. It kept all 2,328 previous matches and found 133 more. No pair landed on a wrong field. All 12 repeated-picture controls were unchanged.

The original [Beta 3 check](../beta3/FIELDS.md) verified a correction that could only remove bad pairs. New pairs fail its subset check even if correct. The [new check](field_recovery.py) leaves the old check intact and verifies that every old pair survives, every new pair has the exact source index prescribed by the field order, and every unchanged map keeps the same output bytes. It uses the same decoder, clocks, control sources and capture routine, including the reverse pass and both filter outputs.

Run the offline check from this directory with the benchmark dependencies installed.

```sh
python3 -IB field_recovery.py
```

For a fresh run use the V50 control build and cache from the [Beta 3 instructions](../beta3/FIELDS.md), and the matching BUILD directory from the [Beta 4 replay](RESULTS.md). The argument named fields2 takes the new build. Choose an unused output file.

```sh
python3 -IB field_recovery.py --cache "$CACHE" --v50 "$V50" --fields2 "$BUILD" --out "$OUT/checks-b4.jsonl"
```
