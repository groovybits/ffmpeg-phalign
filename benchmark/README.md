# Ensomnia Labs Alignment Benchmark 1.0

[Current release benchmark · 386 fixed comparisons](experiments/beta3/FIELDS.md) · Field timing, Beta 2 comparison, remaining coverage and replay commands. Earlier benchmark reports retain their original scope.

[Beta 4 fixed replay](experiments/beta4/RESULTS.md) · [60 later field checks](experiments/beta4/FIELDS.md) · [400 ms cut with and without sound](experiments/audio-assist/RECOVERY.md)

[Earlier diagnostic · optional audio on a 30 to 15 fps conversion](experiments/audio-assist/) · Separate from the release score. Compare identical pictures with PCM, AAC, silence and shifted sound.

[Beta 3 to stable](https://github.com/groovybits/videobench/blob/main/RELEASE.md#beta-3-to-stable) · [Full Beta 3 replay and timing checks](experiments/beta3/) · [Paired controls](experiments/brackets/paired/) · [Initial results](RESULTS.md) · [Machine-readable summary](evidence/summary.json) · [Case ledger](evidence/cases.csv) · [Build check](https://github.com/groovybits/ffmpeg-phalign/actions/workflows/benchmark.yml)

This is the public RC1 test protocol for the Rust FrameAlign CLI and the FFmpeg **framealign** filter that uses its Rust core. The native **phalign** filter is a separate implementation. Protocol 1.0 does not change the software release number. The comparison uses picture-only completed-file mode, with file recovery enabled in both programs.

[Docker, Podman and full local runs](RUNS.md) · [Automatic picture normalization and motion review](experiments/normalize/) · [Broadcast crops and edge sharpness](experiments/geometry/) · [Edge softness and deletion boundaries](experiments/edges/) · [Blends in accepted pairs](experiments/splice/) · [Checking accepted cut endpoints](experiments/locked/) · [Moving tickers and independent program timing](experiments/ticker/) · [Program matching above different tickers](experiments/program/) · [Weak blends between reliable neighbors](experiments/brackets/)

## Reproduce a case

Use Python 3.11+, NumPy, curl, ffprobe and FFmpeg with FFV1, libx264, 10-bit libx265, MPEG-2, bwdif, yadif and minterpolate. The assembly FFmpeg on PATH is independent of the patched executable passed to the runner. From this directory run

```sh
python3 -m unittest test_bench
python3 bench.py --list
python3 bench.py --source bus --case motion_2x --export /tmp/bench-motion
```

Choose a new destination. The export contains a.mkv, b.mkv and truth.json. Indices are zero-based in presentation order. Each entry of lineage lists the A pictures contributing to one B picture. An empty list denotes foreign content. The HEVC case also exports native10.mkv. Generation does not require the matcher.

Downloads use HTTPS, a byte limit and a pinned SHA-256 check before decoding. The largest object is a 67,185,261-byte prefix. Each temporary group contains at most two inputs plus one case at a time. The runner checks for 16 GiB free plus 256 MiB scratch before downloads and cases. You can change the floor with --floor-gib. Provide --cache DIR to use files named in [sources.json](sources.json) and --offline to require them. Cache files are read only. Exports persist. Source videos and generated clips do not belong in this repository.

## Compare builds

| Profile | Rust | FFmpeg patches |
| --- | --- | --- |
| [Suite Beta 2](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.2) | [48cda30](https://github.com/groovybits/framealign/tree/48cda30e3268074264cd409f2d78fef244dfbad4) | [3de899f](https://github.com/groovybits/ffmpeg-phalign/tree/3de899fb6b960688b51d9accde22baef430d0517) |
| Opt-in regional research | [bf1836d](https://github.com/groovybits/framealign/tree/bf1836d051a37999611fb9af6cfc54f02fc61812) | [fbbb9db](https://github.com/groovybits/ffmpeg-phalign/tree/fbbb9db444dd13072fe54c00e3837e1397060b9f) |

Follow the [bridge build instructions](https://github.com/groovybits/ffmpeg-phalign/blob/27f1cfb7a2287a58df4ec55cd24cd4199ebaaff2/crate-test/MULTI.md#reproduce-the-comparison) with the revisions in this table. Set BETA and NEXT to the respective directories containing framealign and the patched ffmpeg. Keep the assembly tools on PATH fixed across runs.

```sh
for split in development evaluation
do
  python3 bench.py --split "$split" --out "/tmp/bench-$split" \
    --beta2 "$BETA/framealign" "$BETA/ffmpeg" \
    --regional "$NEXT/framealign" "$NEXT/ffmpeg"
done
```

Either profile can run alone. Each run.json records the exact binaries, dependencies, scripts and expected cases. Each case file contains input clocks, decoded pixel digests, edit truth, both maps oriented A→B and scores. Compare the decoded digests when reproducing results across machines. Different FFmpeg builds can change pixels. A run missing a case is incomplete.

## What is frozen

* **Core** uses seven progressive sources with 35 cases each plus six cases each for two field recordings. Three progressive sources and PAL are for development. Four progressive sources and the NTSC sample are for evaluation. Two more source families are reserved and the runner does not select them.
* **Crowd** is a separate, optional research track with two development and two evaluation sources. Use --track crowd --cache DIR --offline with a permitted local copy. It never auto-downloads or exports these videos. The baseline compares resized 8-bit code values from HDR sources. It does not assess HDR fidelity.
* Keep all renditions, segments and takes from a source on the same side of the split. Ad inserts and unrelated comparisons use a different source within the same split. A source may serve both roles. Freeze builds, recipes and scoring before evaluation. After results inform tuning, use them as regression tests. Confirm the next change on new sources. Never combine these counts with prior private footage or generated stress tests.
* v1 covers short excerpts. It does not measure long-range search, live memory, audio sync, the prevalence of errors in broadcasts or a sense of picture quality. Each recipe has equal presence per applicable source. Publish condition and source breakdowns alongside any pooled rate.

## How the test tape is made

[media.py](media.py) assigns clocks to 120 normalized 256×144 YUV420p pictures, then authors each edit before lossy compression. The progressive tests preserve the source raster ratio with padding. They do not infer SD clean aperture or correct a missing display aspect tag. FFV1 is the reference. AVC uses CRF 24 or 38, B pictures and GOP limits from 12 through 120. HEVC Main 10 round-trips the 8-bit proxy through a 10-bit encode and an explicit 8-bit decode. This path cannot restore source precision.

The matrix includes lossless identity, standard and harsh transcodes, resolution loss, moving ticker plus bug, contrast and saturation, a one-picture drop, a 48-picture cut, head trim, foreign insert, freeze, replay, blackout and unrelated content. Rate tests cover halving 59.94, 30→25, progressive 3:2 repeats from 23.976→59.94, a variable clock starting at 83 ms and a 24→25 speed change. Repeats here are whole pictures. Linear and motion-compensated 24→48 interpolation must preserve every even anchor before compression. An additional test injects 12% of the next picture periodically. A synthetic slot stays marked even when its pixels happen to equal an endpoint. Those coincidences are counted separately.

[fields.py](fields.py) weaves successive instants into top-first 59.94-field/s or bottom-first 50-field/s MPEG-2. It checks luma row ancestry and decoded field flags. Compare field-rate bwdif and yadif, single-rate bwdif, reversed field order, progressive re-encoding with comb lines retained, and scaled comb artifacts. Single-rate keeps the first field instant. Reversed order swaps each adjacent pair. Burned lines combine two instants. Labels describe the operation, even in still regions where a comb may be invisible.

Native PAL and NTSC use 60 complete frames and a field-rate bwdif reference. The bwdif delivery is therefore a reconstruction control. PAL DV reports bottom first. The 720×486 football file declares progressive at 30/1, while idet classified 95 of the first 96 as bottom first in single-frame mode. We force bottom first as a diagnostic assumption. Treat this example separately from known woven truth.

## Scoring rules

1. Each build runs the CLI and the real FFmpeg graph in both input orders. [compare.py](compare.py) checks frame counts, monotone coordinates, distances, steps, timestamps, unscored gap hints and bytes on both output pins. A discrepancy aborts the strict run. Graph agreement is a consistency test. Both paths share code and can make the same error.
2. [score.py](score.py) uses the authored timeline. Eligibility requires exactly one contributing instant, unique bytes on A and one singleton use of that instant on B. The denominator is fixed before lossy delivery. Correct means the exact eligible coordinates. Precision divides correct by all accepted pairs. Coverage divides correct by eligible. An empty denominator has no percentage.
3. Report repeated on-time and indistinguishable pictures separately. Also count distinct source instants found at any legitimate copy. A cadence of only repeats can have zero unique pairs even with perfect instant recovery. The longest increasing chain is the best possible unique count for a monotone output. Wrong field order can make that ceiling half the nominal target.
4. Count one-frame and larger timing errors, mixed slots accepted, foreign pictures accepted and clips returning zero pairs. A timed deinterlaced reconstruction can be correct for alignment. A two-instant mixture cannot earn unique credit. Modified pixels are not automatically safe to feed into quality metrics.
5. Measure added and lost correct coordinates independently. Count additions outside the strict target too. For edits measure the delay to the first three consecutive correct unique pictures after the boundary. Keep failed relocks visible. Score forward once and report reverse separately.

## Sources and attribution

The [Xiph collection](https://media.xiph.org/video/derf/) supplies the CIF files and VQEG football. The [FFmpeg DV archive](https://samples.ffmpeg.org/DV-raw/) supplies small_test2.dv. Consult upstream terms before using media. No source video is included here.

The optional [Beyond8Bits](https://live.ece.utexas.edu/research/beyond8bits/index.html) material comes from the Laboratory for Image and Video Engineering (LIVE), University of Texas at Austin. Use the four Crowd reference filenames in the manifest with the provider's full notice and terms. The provider restricts video use to noncommercial research. Our split is separate from its upstream training split. We use neither opinion scores nor their official test partition.

* Saini et al., [Seeing Beyond8Bits](https://arxiv.org/abs/2603.00938), 2026.
* Saini et al., [CHUG](https://doi.org/10.1109/ICIP55913.2025.11084488), ICIP 2025.
* Saini et al., *BrightRate*, WACV 2026, pp. 1522–1532.
