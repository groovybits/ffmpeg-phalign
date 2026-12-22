# Beta 3 · When motion in part of the picture helps identify a blend

[v46 · Prediction tests exposed 96 lost matches. The correction restored 78.](CURVATURE.md)

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v45 research

[Shared Rust code](https://github.com/groovybits/framealign/blob/be9ea94436053622cef474fa72b357db679cfc60/regional/temporal_mix.rs) · [FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/d73c8dd754d038c060d2e5ae1ca9511e9d2d4e3b/BRIDGE.md) · [v44 baseline](BLENDS.md) · [397 comparison records](v45.json)

## What changed

Five more blended frames stayed out of quality scoring. All five came from Portrait Active at zero-based positions 88, 98, 103, 108 and 113. The edit adds 12% of the following frame before compression. The new test made no other changes to accepted coordinates on the fixed benchmark. It kept every previously correct match.

| Split | Comparisons | Correct / eligible | Missed | Correct / accepted | Accepted blends, v44 → v45 | Wrong time | Correct lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Evaluation | 216 | 8,310 / 18,936 | 10,626 | 8,310 / 8,354 | 49 → 44 | 0 | 0 |
| Development | 181 | 8,572 / 15,850 | 7,278 | 8,572 / 8,669 | 79 → 79 | 18 | 0 |

Evaluation precision rose from 99.41% to 99.47%. Coverage held at 43.88%. Across v44 and v45 the matcher now excludes 39 of the 83 baseline evaluation blends. The earlier three timing slips and 50 ambiguous repeats remain excluded. Development still has 18 wrong times with reversed field order. These short inputs informed development. Both reserve sources remain sealed.

Each case ran in both input orders with the Rust CLI and the Rust-backed FFmpeg framealign filter. It counts once. The [replay](replay.py) checks both FFmpeg output streams, clocks, coordinates, step data and distances. The [comparison](tiles.py) rejects any new match, loss of a correct pair, exclusion of a non-blend or distance change on a retained pair. Across both orders, child CPU time for the evaluation CLI and graph was 105.95 and 88.56 seconds respectively. Development used 90.92 and 76.69 seconds. Other tests ran concurrently. The measurements include process costs and exclude input preparation.

## Why the whole picture still matters

A small moving subject can carry the signal while noise in the background hides it. We divide the picture into 16×16 tiles. A tile qualifies when its average before-to-after motion across both inputs reaches eight luma levels RMS on 2×2 cell means. Selection uses motion alone. We pool complete qualifying tiles if there are at least five and they cover at least 1/32 of the picture. The full-picture measurement includes partial edge tiles.

**The first version discarded seven correct News frames** on an HEVC encode without added blends. Restricting the view made a recurring difference look strong enough at frames 72, 82, 87, 92, 97, 102 and 107. The [saved measurements](tile-sums.json) and [independent calculation](tile_check.py) reproduce that failure and the correction on the same decoded pictures.

The new measurement can compensate for weak whole-picture correlation. The full picture must still show at least four levels of RMS motion, an excess slope of 0.03 to 0.11 in magnitude and a center slope of at least 0.02 in the same direction. The selected tiles must agree in direction and pass the [full directional test](BLENDS.md#why-each-center-needs-its-own-evidence). Each view independently needs seven observations, allowing one clean interruption. We combine only completed sequences. This kept all seven News pairs and still excluded the five Portrait Active blends.

Both views use one pixel pass and a bounded window of at most 85 centers plus one neighbor on each end. This is opt-in regional recovery on completed clips. It does not establish continuous live behavior. The native phalign filter and Beta 2 defaults are unchanged.

## Additional controls

| Group | Comparisons | Clean pairs retained | Blends accepted in v44 | Additional blends withheld | Clean lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Interrupted sequences | 30 | 2,541 | 370 | 29 | 0 |
| Later portions of four sources | 32 | 2,625 | 314 | 8 | 0 |
| Different spacing and generated controls | 28 | 2,708 | 319 | 4 | 0 |

The [62 paired records](moving-controls.jsonl) use the [same 30 interrupted sequences](skipped.jsonl) plus eight trials each on later portions of Crew, Foreman, Mobile and News. The original 30 reuse the saved v44 results after checking both decoded hashes. All 32 later trials ran on both builds. The recipes include clean AVC, heavily compressed AVC, HEVC, 1% blends, both donor directions and a deliberately clean position. The HEVC inputs share one 10-to-8-bit decode. No claim about native 10-bit precision follows. The [28 cadence cases](v45-cadence.jsonl) reuse the same [v44 inputs and baseline](v44-cadence.jsonl). Groups share footage and are separate from the benchmark.

All eight new exclusions on the later windows came from one Crew encode with 13% of the previous picture every fifth frame and one skipped edit. In both orders the v45 FFmpeg graph with cadence recovery enabled sent 103 samples to VMAF. There were 98 correct pairs and five remaining blends. The original v44 regional map contained 111 pairs. Reversing the inputs checks the map and sample count only. VMAF is directional.

## What remains

The [first unsatisfied full-picture check](residuals.json) on the 44 remaining evaluation blends was low motion in 16, weak or out-of-range excess in 18, center disagreement in two and insufficient recurring support in eight. Crew has 22 remaining blends, News 16, Foreman two, Portrait Active two and Landscape Quiet two. These diagnostics describe the residual cases after v45. They do not establish a single physical cause.

The separate [Crew ticker and deletion test](../brackets/paired/) still has two false accepts and two misses at the 1% center. Each comparison kept the other 38 correct pairs. The 44 quiet controls and 24 extra repeat controls were unchanged. This gate is open.

## Reproduce

Use the [benchmark environment](README.md), Python 3.11 or newer and NumPy. Check saved evidence from this directory without media.

```sh
python3 -B -m unittest test_audit test_blends test_tiles
python3 -IB tiles.py
python3 -IB tile_check.py
python3 -IB moving_controls.py
```

For a full replay, use the pinned v45 builds above and the [v44 builds](BLENDS.md) with executables named framealign and ffmpeg in each build directory. The older quiet control also needs the [v41 reference](README.md). Use the verified non-reserve source cache and matching encoder versions. The cadence probe prints predictions for an older rule. Use moving_controls.py for changes to actual accepted pairs.

```sh
out=$(mktemp -d)
python3 -IB replay.py --build "$V45" --cache "$CACHE" --out "$out/run"
python3 -IB tiles.py --run "$out/run"
python3 -IB tile_check.py --cache "$CACHE" --out "$out/tiles.json"
cmp "$out/tiles.json" tile-sums.json
python3 -IB cadence_probe.py --build "$V45" --cache "$CACHE" --out "$out/probe.jsonl"
python3 -IB moving_controls.py --v44 "$V44" --v45 "$V45" --cache "$CACHE" \
  --out "$out/controls.jsonl" --probe "$out/probe.jsonl"
cmp "$out/controls.jsonl" moving-controls.jsonl
cmp "$out/probe.jsonl" v45-cadence.jsonl
python3 -IB controls.py --v41 "$V41" --v42 "$V45" --cache "$CACHE" --out "$out/quiet.jsonl"
cmp "$out/quiet.jsonl" controls.jsonl
python3 -IB replay_edges.py --build "$V45" --cache "$CACHE" --out "$out/edges.jsonl"
cmp "$out/edges.jsonl" v43-edges.jsonl
python3 -IB tile_vmaf.py --build "$V45" --cache "$CACHE" --out "$out/crew"
```

The [Crew demonstration](tile_vmaf.py) leaves reference.mkv and encoded.mkv in the new crew folder for inspection. It verifies the two decoded inputs, both maps entering libvmaf and both sample counts. No recordings are distributed here.
