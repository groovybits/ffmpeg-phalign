# Optional audio on a rate change

[Beta 4 results for the 400 ms cut](RECOVERY.md) · [Fixed video measurements](../beta4/RESULTS.md)

December 22, 2026. This Beta 3 diagnostic is separate from the [386 fixed comparisons](../beta3/FIELDS.md). The first 200 ms of the reference are absent from the delivery in the most informative example. Both files begin with timestamp zero. This removes a shared time origin. The same decoded pictures were tested with matching audio, silence and deliberately unsynchronized audio. With the correct soundtrack, **6 of 42 matches became 27 of 42**, with all six original matches retained. The two audio controls stayed at six.

| Generated 30 → 15 fps | Eligible | Picture only | With audio | Correct gained | Lost | Wrong |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Beacon, same origin | 45 | 8 | 29 | 21 | 0 | 0 |
| Traffic, same origin | 45 | 29 | 29 | 0 | 0 | 0 |
| Beacon, 200 ms removed, matching PCM | 42 | 6 | 27 | 21 | 0 | 0 |
| Same delivery with 96 kb/s AAC | 42 | 6 | 27 | 21 | 0 | 0 |
| Same pictures, silent delivery | 42 | 6 | 6 | 0 | 0 | 0 |
| Same pictures, untrimmed sound at the start | 42 | 6 | 6 | 0 | 0 | 0 |
| Beacon, 400 ms removed, matching PCM | 39 | 3 | 3 | 0 | 0 | 0 |
| Same pictures, silent delivery | 39 | 3 | 3 | 0 | 0 | 0 |
| Same pictures, untrimmed sound at the start | 39 | 3 | 3 | 0 | 0 | 0 |

The 200 ms edit improved from 14.29% to 64.29%. The same 21 added pairs survived 96 kb/s AAC encoding. The same-origin examples also ran with a declared common clock, yielding exactly the audio-assisted pairs without sound. These examples reuse two synthetic sequences and the added pairs overlap. Do not sum the gains or infer a gain on natural footage. The original sound is deterministic broadband noise. The 200 ms case was added after observing the 400 ms result.

The 400 ms edit begins where the moving background stops. All three baseline locks occur near the end of the clip. The matcher recorded 253 acoustic anchors and rejected 22 proposals on the visual support check. The 2:1 recovery rule also requires at least four initial locks. The 22 rejections are not known recoverable matches. A next test could validate local motion before the first confirmed pair independently of sound.

## Method

The reference is a three-second 30 fps clip. The 15 fps delivery keeps every other frame after trimming zero, six or twelve reference frames. The uncompressed reference frames are distinct. A match earns credit only when zero-based delivery frame `j` maps to reference frame `2 * j + trim` using the authored edit. No image similarity threshold defines ground truth.

The generator creates 256 × 144 YUV420p video and synthetic 48 kHz mono PCM. H.264 uses the veryfast preset with CRF 20 on A and 33 on B. The AAC test stream-copies B's encoded pictures to MP4, encodes the audio at 96 kb/s, then checks that the video timestamps and decoded pictures stayed unchanged. For each trim, the runner requires identical decoded picture hashes across soundtrack variants. The offset control keeps the start of the original sound while trimming the picture.

The same files pass through both searches. Every mode uses conditional file recovery and up to two regional guesses per unmatched picture per direction. An audio fingerprint can redirect the second guess. Acceptance still requires reciprocal picture evidence. This equalizes the candidate budget. Processing time can differ.

| Mode | Rust CLI option | FFmpeg filter setting |
| --- | --- | --- |
| Pictures | `--regional-recovery` | `framealign=regional_recovery=1` |
| Sound and pictures | `--regional-audio` | `avalign=regional_recovery=1` |
| Known common clock | `--regional-clock` | `framealign=regional_recovery=2` |

All nine runs use both input orders. Two same-origin runs also have a clock control. These 40 checks compare Rust and FFmpeg pair identities, distances, timestamps, steps, gap hints and output video pixels. An order reversal must preserve the pair map and distances. Each table row counts both orders once. This measures optional native modes. The browser preview and native `phalign` have different paths.

## Reproduce

Build the [FrameAlign CLI](https://github.com/groovybits/framealign/tree/0b1519f9fc97eedb14cd4bac8c81d3243d07b4e0) and [patched FFmpeg](https://github.com/groovybits/ffmpeg-phalign/blob/fcd59b7d6599cf40d7d6af10ae3c49403ee8106f/BRIDGE.md) from the linked revisions. Set `CLI` and `FF` to those executables. The generator requires Python 3.11+, NumPy and a separate general FFmpeg with libx264, AAC and ffprobe. From the repository root, run

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3 -B benchmark/experiments/audio-assist/measure.py "$CLI" "$FF" --check > audio-run.json
```

Use `--host` and `--probe` to override the general `ffmpeg` and `ffprobe` on PATH. The runner uses temporary synthetic clips only. It prints measurements to stderr and writes JSON to stdout. All runs verify control relationships, adapter parity, order symmetry, picture identity, zero lost matches and zero wrong matches. `--check` additionally compares every saved case, including decoded input hashes, pair maps and counters. Codec versions and build options can change decoded bytes. The original run used FFmpeg 9.0.1 and NumPy 2.5.2.

[Original PCM maps and hashes](stats.json) · [Original AAC map](aac.json) · [Runner](measure.py) · [Fixture and parity checks](fixtures.py)

The saved hashes identify the original executables and three source helpers at ffmpeg-phalign revision `27f1cfb7a2287a58df4ec55cd24cd4199ebaaff2`. The standalone reproduction records its own script and executable hashes separately. These provenance fields can differ across builds. Only the case records enter the exact reproduction check.
