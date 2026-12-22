# Beta 5 research · Missing segments and clock changes

Four short synthetic comparisons check how the native file matchers handle disruptions in a 60 to 30 fps conversion. The reference contains 120 distinct pictures. The rendition contains every second original, selected before either H.264 encode. Each delivery picture therefore has exactly one known reference index.

| Disruption in the rendition | Before event, Beta 4 → candidate | After event, Beta 4 → candidate | Total, Beta 4 → candidate | Lost | Wrong |
|---|---:|---:|---:|---:|---:|
| Second HLS segment missing | 11 → 12 of 15 | 25 → 28 of 30 | 36 → 40 of 45 | 0 | 0 |
| Third HLS segment missing | 25 → 27 of 30 | 11 → 13 of 15 | 36 → 40 of 45 | 0 | 0 |
| TS clock steps ahead 400 ms | 25 → 27 of 30 | 25 → 28 of 30 | 50 → 55 of 60 | 0 | 0 |
| TS clock returns to its start | 25 → 27 of 30 | 25 → 28 of 30 | 50 → 55 of 60 | 0 | 0 |

The candidate kept all 172 previously accepted pairs and recovered 18, reaching 190 of 210. These tests reuse one source. Keep the counts separate from the fixed release scorecard.

## How to reproduce

Use Python 3, FFmpeg with libx264, and ffprobe on the command path. The recorded run used FFmpeg 9.0.1. Each native build directory must contain its matching `framealign` executable and patched `ffmpeg` executable. Run from this directory with `BETA4` and `CANDIDATE` set to those directories.

```sh
python3 -IB transport.py --baseline "$BETA4" --trial "$CANDIDATE" --out replay.json
diff -u transport.json replay.json
```

The script uses [the existing pair and pixel checker](../cadence-repeat/outputs.py) through [run.py](../cadence-repeat/run.py). Each case runs in both input orders. The Rust CLI must agree with the filter log and both ordered FFmpeg video outputs. Every previous coordinate must survive, and each addition must match the known pre-encode index. The [recorded results](transport.json) list every gain and separate the two sides of each event.

## Scope

The script writes a local HLS VOD playlist with four independently decodable half-second segments. It moves one segment out of reach while keeping the original playlist entry, checks that the demuxer reports the missing file, then captures the surviving video as MPEG-TS without re-encoding. The clock tests keep every picture and mark the TS discontinuity while shifting timestamps at the one-second boundary. The script verifies all surviving decoded picture hashes and 90 kHz timestamps against the intact transport before invoking the matchers.

These checks cover file playback of captured transport streams. They do not measure live playlist retries, player buffering or internal clock rewriting by a decoder.
