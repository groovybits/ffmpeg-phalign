# Beta 3 · Which recurring blends should stay out of quality scoring?

[v45 · Motion in part of the picture and the seven clean frames it almost cost](TILES.md)

Christi Kennedy · Ensomnia Labs · December 22, 2026 · v44 research

[Shared Rust implementation](https://github.com/groovybits/framealign/blob/7d2dcd727c0362237d8109ee637dafb741f7d10f/regional/temporal_mix.rs) · [FFmpeg integration](https://github.com/groovybits/ffmpeg-phalign/blob/8abd4867129d5eb4dd49035faff7b292bb5a01d5/BRIDGE.md) · [Per-case evidence](v44.json) · [v43 baseline](REPEATS.md)

## Results on the fixed benchmark

The regional pass kept every previously correct pair and withheld 34 of 83 blends on the evaluation split. The 34 came from Foreman (19 of 21) and Portrait Active (15 of 22). The development split gained 18 correct exclusions, seven on Bus and eleven on Mobile. No coordinates were added. An exclusion keeps an uncertain pair out of quality scoring. It does not recover the original picture.

| Split | Cases | Correct / eligible | Missed | Correct / accepted | Accepted blends, v43 → v44 | Wrong time | Correct lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Evaluation | 216 | 8,310 / 18,936 | 10,626 | 8,310 / 8,359 | 83 → 49 | 0 | 0 |
| Development | 181 | 8,572 / 15,850 | 7,278 | 8,572 / 8,669 | 97 → 79 | 18 | 0 |

Evaluation precision rose from 99.01% to 99.41%. Coverage stayed at 43.88%. The 18 development timing errors involve reversed field order. These short regression clips informed development. They cannot measure how common an error is on a streaming service. Both reserve sources remain sealed.

Each comparison ran through the standalone program and the Rust-backed FFmpeg framealign filter in both input orders. It counts once. The [runner](replay.py) and [transport check](../../compare.py) compare pair coordinates, Hamming distances, cadence steps, elapsed timestamps, unscored hints and both raw output streams. The [verifier](blends.py) requires unchanged distances on retained coordinates and permits only removal of authored blends. The v43 and v44 records both reference the v42 ledger for unchanged traces. The native phalign filter remains separate.

Child CPU seconds across both orders were 106.83 for evaluation CLI, 89.64 for evaluation graph, 91.44 for development CLI and 77.61 for development graph. Concurrent tests shared this machine. These measurements include subprocess costs and exclude fixture construction. They do not establish throughput.

## Why each center needs its own evidence

A repeating difference can come from the encoder. The [previous six-vote test](REPEATS.md#a-new-test-rejects-the-six-vote-rule) would discard 22 good pairs on later windows. We now compare the signed luma difference at the center with the mean of the differences immediately before and after. That removes constant differences and linear drift. We measure how much the remainder points along the change from the previous to the following picture, averaged across both inputs. We also require that the original center difference points the same way. Neighboring changes alone can otherwise flag a byte-identical center. A regression test exercises that case.

Each observation uses 2×2 luma means. For motion M and residual R = B − A, let D be the center R minus the mean of the adjacent R values. The slope is the dot product of M and D divided by the energy of M. M is the mean of the two next-minus-previous luma changes. We require RMS motion of at least four levels, absolute slope between 0.03 and 0.11, absolute cosine of at least 0.15 and a same-direction slope of at least 0.02 on the center R alone. These are empirical cutoffs. The slope is not a measured blend percentage.

The test checks spacings of 2 through 12 pictures and requires seven same-sign observations with a mean magnitude of at least 0.04. Eight slots can contain one interruption. Both endpoints must pass. The interruption itself is never inferred. At least 70% of the intervening positions must supply measurements, with mean absolute slope at most 60% of the supported mean. Measured positions must stay on the same diagonal with relative clock variation within 2 ms. A missing off-phase observation reduces coverage. A window contains at most 85 centers plus one neighbor at each end. This is an opt-in, completed-file check.

## What remains

The [independent calculation](residual_audit.py) reconstructs all 11 weak-mix decisions from [saved observations](residuals.json) on the old accepted pairs. Each injection uses 12% of the following frame before compression. A frame appears in the first applicable failure column.

| Evaluation source | Withheld | Too little motion | Excess signal outside limits | Center disagrees | Insufficient sequence support |
| --- | ---: | ---: | ---: | ---: | ---: |
| Crew | 0 | 1 | 14 | 2 | 5 |
| Foreman | 19 | 0 | 2 | 0 | 0 |
| News | 0 | 13 | 0 | 0 | 3 |
| Portrait Active | 15 | 0 | 5 | 0 | 2 |
| Landscape Quiet | 0 | 2 | 0 | 0 | 0 |
| Total | 34 | 16 | 21 | 2 | 10 |

The separate eight Crew ticker and deletion controls still have two false accepts and two misses at the 1% target, with 38 other correct pairs per comparison intact. All 44 quiet-scene controls and 24 extra repeat controls retained their v43 decisions. On the Foreman weak-mix comparison, a downstream VMAF check with cadence recovery enabled in both orders received 94 pairs, 92 correct and two remaining blends. Its score would still include both errors.

## Clean interruptions

The [28 later-window and generated controls](v44-cadence.jsonl) kept all 2,708 previously correct pairs, including all 22 threatened by the earlier rule. The new build withheld 27 of 346 accepted blends on those controls. All 27 were in every-fourth-picture tests. The 64 irregular and 90 one-percent blends remained. These counts are separate from the fixed benchmark.

A second [30-case challenge](skipped.jsonl) left one clean frame in a recurring sequence of blends. Five sources each ran with six edits or encodes. The first three use the same 12% injection and spacing as the fixed weak-mix cases. The prior-frame trial uses 14% in the opposite direction every sixth picture. The HEVC trial uses 16% every fifth picture and a single shared 10-to-8-bit decode before matching. Heavy AVC uses 13% of the previous picture every fourth frame. These are variations of the same sources. They do not establish native 10-bit support or performance on new footage.

| Trial | Clean centers retained / 5 | Correct pairs preserved | Accepted blends before | Withheld by v44 |
| --- | ---: | ---: | ---: | ---: |
| Early skip | 5 | 483 | 105 | 39 |
| Middle skip | 5 | 483 | 106 | 49 |
| Late skip | 5 | 481 | 105 | 51 |
| Previous donor | 5 | 495 | 92 | 35 |
| Normalized HEVC | 5 | 480 | 103 | 7 |
| Heavy AVC | 2 | 119 | 40 | 0 |

Both builds kept the same 27 of 30 deliberately clean positions. The missing three were already absent on heavily compressed Crew, Foreman and Mobile. The [paired checker](blend_controls.py) confirms all 2,541 previously correct coordinates were preserved. The new pass withheld 181 of 551 previously accepted blends. The three omitted clean centers are misses, excluded from the preserved-pair count.

## Reproduce the checks

The [benchmark instructions](README.md) describe source hashes and prerequisites. Use the regional builds pinned above for v44 and the [previous pins](REPEATS.md) for v43. Each build folder contains framealign and ffmpeg. The original quiet regression also uses the v41 reference. No benchmark footage is checked in.

Verify the saved records from this directory without downloading media.

```sh
python3 -B -m unittest test_audit test_blends
python3 -IB blends.py
python3 -IB residual_audit.py
python3 -IB blend_controls.py
```

To regenerate the measurements, use an empty output directory and the verified development and evaluation inputs. Keep the reserve sources sealed. The replay resumes completed cases only with unchanged inputs and builds. The cadence probe also prints the older six-vote diagnostic. Use blend_controls.py for actual changes to accepted pairs.

```sh
out=$(mktemp -d)
python3 -IB replay.py --build "$V44" --cache "$CACHE" --out "$out/run"
python3 -IB blends.py --run "$out/run"
python3 -IB residual_audit.py --cache "$CACHE" --out "$out/residuals.json"
python3 -IB cadence_probe.py --build "$V44" --cache "$CACHE" --out "$out/probe.jsonl"
python3 -IB blend_controls.py --v43 "$V43" --v44 "$V44" --cache "$CACHE" \
  --out "$out/skipped.jsonl" --probe "$out/probe.jsonl"
cmp "$out/skipped.jsonl" skipped.jsonl
cmp "$out/probe.jsonl" v44-cadence.jsonl
python3 -IB controls.py --v41 "$V41" --v42 "$V44" --cache "$CACHE" --out "$out/controls.jsonl"
cmp "$out/controls.jsonl" controls.jsonl
python3 -IB replay_edges.py --build "$V44" --cache "$CACHE" --out "$out/edges.jsonl"
cmp "$out/edges.jsonl" v43-edges.jsonl
```

For a direct quality check, create the Foreman pair from the cached source using the same recipe and run the graph in both orders. Only the sample count is meaningful for this check. Reversing reference and encode changes the interpretation of VMAF.

```sh
python3 -B - "$CACHE" "$out" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0,'.')
from replay import m, bench
cache, root = map(Path,sys.argv[1:])
ref = m.decode(m.source(bench.BY_ID['foreman'],cache,root,True,16*2**30),m.N,True)
data, truth, ar, br, pts, _ = m.progressive(ref,'weak_mix')
m.encode(ref,ar,root/'a.mkv','identity')
m.encode(data,br,root/'b.mkv','weak_mix',pts)
PY
(
  cd "$out" || exit 1
  for first in a b; do
    if [ "$first" = a ]; then set -- a b; else set -- b a; fi
    "$V44/ffmpeg" -nostdin -hide_banner -nostats -xerror -filter_complex_threads 1 \
      -i "$1.mkv" -i "$2.mkv" -filter_complex \
      '[0:v][1:v]framealign=texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1:file_recovery=1:trace_gaps=1:regional_recovery=1:cadence_recovery=1[a][b];[b][a]libvmaf=log_fmt=json:log_path=score.json:n_threads=1[q]' \
      -map '[q]' -f null - || exit 1
    python3 -c 'import json; print(len(json.load(open("score.json"))["frames"]))'
  done
)
```
