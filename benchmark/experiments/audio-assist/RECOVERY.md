# Beta 4 research · Sound after a 400 ms cut

Matching sound helped the native candidate recover **24 of 39 pairs (61.54%)** on a generated Beacon clip. [Beta 3](README.md) found 3 with sound. The 21 additional pairs survived AAC encoding. 15 remain unanswered. No previously correct pair was lost in its own mode and no incorrect pair was accepted in these tests.

The reference lasts three seconds at 30 fps. The delivery omits 12 pictures, keeps every other picture and resets timestamps to zero. Delivery picture j corresponds to reference picture 12 + 2 × j. All rows reuse that edit. The last row substitutes unrelated Traffic pictures with the same soundtrack and has no eligible pairs.

| Delivery | Pictures only | With sound | Sound delay | A/V difference |
|---|---:|---:|---:|---:|
| Matching PCM | 3 | 24 | -400 ms | 0 ms |
| 96 kb/s AAC | 3 | 24 | Unknown | Unknown |
| Silence | 3 | 3 | Unknown | Unknown |
| Independent noise | 3 | 3 | Unknown | Unknown |
| Sound early by 1 tick | 3 | 3 | -433.333 ms | -33.333 ms |
| Sound late by 1 tick | 3 | 3 | -366.667 ms | 33.333 ms |
| 100 ms sound deletion | 3 | 12 | Unknown | Unknown |
| 500 ppm clock stretch | 3 | 24 | Unknown | Unknown |
| Other video, same sound | 0 | 0 | -400 ms | Unknown |

Sound delay is delivery time minus reference time. Reversing inputs negates each known offset. One tick is 1/30 second. A/V difference subtracts the video delay from the sound delay. The unrelated pictures have no A/V comparison even though the sound aligns. AAC fingerprints guided picture matching while the constant sound offset remained unknown.

The sound is generated broadband noise. The audio deletion starts at 1.2 seconds and uses independent tail padding. The stretch accumulates about 1.3 ms in 2.6 seconds. Withholding a constant offset does not establish a drift estimate. The nine original comparisons and these nine control rows overlap. Do not sum gains across rows or add them to the [fixed 386 comparisons](../beta3/FIELDS.md).

## Verify and replay

Run from this directory using Python 3.11 or later. The offline check compares [original cases](stats.json), [AAC](aac.json), [400 ms controls](baseline.json) and [timing](timing.json) with the [candidate cases](b4-av.json), [controls](b4-guard.json) and [timing](b4-timing.json). It checks coordinate identities and offsets. The media replay additionally checks both input orders, Rust and FFmpeg parity and output samples.

```sh
python3 -IB verify_av.py
```

For a fresh replay, follow the [fixture prerequisites](README.md#reproduce) and build the [matching candidate](../beta4/RESULTS.md). Set CLI and FF to its executables and OUT to a fresh directory. Keep the same encoder versions for identical decoded bytes.

```sh
set -e
mkdir -p "$OUT"
python3 -B measure.py "$CLI" "$FF" > "$OUT/b4-av.json"
python3 -B audio_guards.py "$CLI" "$FF" --baseline baseline.json > "$OUT/b4-guard.json"
python3 -B audio_timing.py "$CLI" "$FF" > "$OUT/b4-timing.json"
python3 -IB verify_av.py --replay "$OUT"
```
