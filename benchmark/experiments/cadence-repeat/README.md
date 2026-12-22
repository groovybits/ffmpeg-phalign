# Which copy represents the missing picture?

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

FFmpeg converted 48 different pictures at 24 fps to 60 at 30 fps. The existing matcher verified all 36 originals with one destination. The other 12 each appeared twice. The [new Rust pass](https://github.com/groovybits/framealign/blob/56032d0f55d0a1dcc35945d7aad9c1332ad9b05a/rate_repeat.rs) recovered one valid delivery for each of the 12. The [FFmpeg wrapper](https://github.com/groovybits/ffmpeg-phalign/blob/1df1aca82ea2b79b64243b72ae66907bdc01d99e/BRIDGE.md#experimental-45-repeats) used the same decisions. This switch is experimental and off by default.

## Results

| Input | Prior correct | With recovery | Wrong / lost |
|---|---:|---:|---:|
| Two-second testsrc2, H.264 CRF 16 | 36/48 | 48/48 | 0 / 0 |
| Fractional 23.976 to 29.97, GOP 15 | 36/48 | 47/48 | 0 / 0 |
| Testsrc2, CRF 23, GOP 12 | 36/48 | 44/48 | 0 / 0 |
| Testsrc2, CRF 32, GOP 60 | 36/48 | 39/48 | 0 / 0 |
| All 21 generated cases, including the four above | 663/825 | 730/825 | 0 / 0 |
| Crew, CRF 16 and 23 | 63/96 | 64/96 | 0 / 0 |
| Akiyo, CRF 16 and 23 | 0/96 | 0/96 | 0 / 0 |
| Crew with a 1% blend replacing both copies | 35/36 | 35/36 | 0 / 0 |
| Isolated Chrome trial of the target clip | 36/48 | 47/48 | 0 / 0 |

Each row counts source identities with at least one exact pre-encode destination. Either valid copy represents its original once. The older strict single-destination score on the target remains 36/36. The gain is **12 correctly represented repeats**. Twelve extra deliveries still have no one-to-one partner. These correlated encodes cannot estimate general accuracy. The Chrome trial used separate browser-decoded pixels and the pinned VideoBench snapshot. One copy exceeded the motion threshold there. The deployed web matcher is unchanged.

The [native results](results.json) count the file profile once. Both directions produced transposed maps. Repeating the target under eager and regional recovery preserved the gain. The [public-source controls](natural/result.json) use the first 48 distinct CIF pictures of two non-reserve Xiph sequences interpreted at 24 fps. Crew gained one match at CRF 16. Akiyo produced no initial locks, leaving no pattern to verify. All 24 altered Crew deliveries stayed out of the output. The next problem is finding trustworthy anchors under little motion. [Earlier ticker errors](../brackets/) remain a separate release concern.

## What the pass checks

Three one-to-two holes must recur every four and five pictures, with two uninterrupted matched steps between holes. The clocks must be regular locally and agree over the corresponding cycles. The pass considers only ambiguous slots. It compares both copies to each other and the original using perceptual hashes and three full 32 by 32 thumbnail planes. It rejects insufficient motion or a residual pointing toward either neighboring source by more than 0.25% of that motion. This threshold was explored on the generated example. It cannot prove that an encoder never blended two pictures.

The matcher uses the first of two qualifying copies. All previous matches stay fixed. Additions cannot seed other decisions. The controls include a phase change, an interruption, unrelated material, incorrect neighbors, shifted chroma, one altered copy, twin blends from 1 to 50%, a short clip and a different frame-rate ratio. See [controls.py](controls.py). The [output checker](outputs.py) verifies pair indices, Hamming distances and the SHA-256 of every decoded frame on each filter output. It checks empty outputs too.

## Reproduce

Use Python 3.10+, Rust, a general FFmpeg with libx264 on PATH, and separate build folders for these two pairs of commits.

| Build | FrameAlign | FFmpeg integration |
|---|---|---|
| v36 | 22b1b516103a872769d83b7c5095f06e668775e7 | 7d1df0898d85b2de97f2e106eacaa2ef9e0f5f8a |
| v37 | 56032d0f55d0a1dcc35945d7aad9c1332ad9b05a | 1df1aca82ea2b79b64243b72ae66907bdc01d99e |

For each pair, run `cargo build --release --locked` in the Rust checkout and `sh build-bridge.sh "$CORE" --enable-muxer=framehash` in the FFmpeg checkout, with CORE set to the absolute Rust checkout path. Place the resulting Rust CLI and patched filter binary under the names `framealign` and `ffmpeg` in the corresponding directory. Keep the ordinary encoder on PATH. The recorded run used FFmpeg 9.0.1. Different encoders and platform rounding can change borderline decisions.

From this directory, with BASELINE and TRIAL pointing to the two builds, choose the appropriate test.

```sh
python3 -IB verify.py
python3 -B demo.py "$TRIAL"
python3 -B run.py --baseline "$BASELINE" --trial "$TRIAL" --out /tmp/cadence-results.json
PYTHONPATH="$PWD:$PWD/../.." python3 -B natural/natural.py --baseline "$BASELINE" --trial "$TRIAL" --download --out /tmp/cadence-natural.json
```

The last command fetches about 87 MiB from Xiph, verifies the benchmark hashes and checks a 13 GiB free-space floor. To work offline, replace `--download` with `--cache /path/to/verified/files`. See the [browser replay](browser/) for the separate experiment. No media is included.

## Separating rate conversion from compression

We held the 48 originals fixed and varied the delivery rate and x264 settings. The controls use the same files as the main test, so do not add these rows to the totals. Each cell shows v36 → v37 correct originals out of 48. Both orders and both interfaces agreed. All retained and new pairs were correct. The two lossless deliveries were verified byte for byte after decoding.

| Source | Self | 24 fps lossless | 24 fps CRF 16 | 30 fps lossless | 30 fps CRF 16 |
|---|---:|---:|---:|---:|---:|
| Crew | 48 → 48 | 48 → 48 | 48 → 48 | 36 → 38 | 36 → 37 |
| Akiyo | 48 → 48 | 48 → 48 | 38 → 38 | 33 → 33 | 0 → 0 |

The Akiyo failure is most severe when repeats and compression occur together. With no first-pass pairs, the new recovery pass has no evidence for a repeating gap. The experiment isolates a condition to investigate. It cannot distinguish loss of motion detail from other causes of ambiguity. The next test should try several consecutive pictures as an anchor and challenge it with a static shot, an unrelated shot and the same shot displaced by one frame.

[Recorded rows](natural/isolation.json) · [Test script](natural/isolate.py)

```sh
PYTHONPATH="$PWD:$PWD/../.." python3 -B natural/isolate.py --baseline "$BASELINE" --trial "$TRIAL" --download --out /tmp/cadence-isolation.json
```
