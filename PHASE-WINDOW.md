# Which half of a 60 fps sequence survived?

December 20, 2026 · Christi Kennedy · [Rust bridge.7](https://github.com/groovybits/framealign/tree/4d86476f08d5eec51bcb75e60a303fe0d1d35a11)

The earlier [two-phase experiment](STRIDE.md) used both complete clips and renumbered both at 30 fps. This diagnostic keeps a moving window and checks actual timestamps from 60 and 30 fps Matroska streams. It answers a timing question only. It emits a phase or abstains. It has no way to add a pair to the matcher or to PSNR or SSIM.

## Why the first rule failed

For each slow frame, supply two consecutive fast pictures. At each step, run the same Rust matcher twice within the last nine such groups, once with even fast positions and once with odd. Require at least six aligned positions, including the center, a consistent zero offset and no support for the other phase. Reject missing or nonmonotonic clocks and elapsed times differing by more than 2 ms within either phase.

In Canopy at CRF 36, the odd pictures survived but the even search won at slow positions 7, 9 and 10. An empty competing map did not mean its picture was a worse match. We now compare the two center candidates directly. If D is squared distance summed across the 32 × 32 luma grid, require

```text
4 × (D(other, slow) − D(chosen, slow)) > D(even, odd)
```

This conservative check removed all three wrong timing decisions. It also withheld eight correct timings. It cannot recover a missing winner. Both decisions are in the [result file](phase-window.json).

## Timing results

| Group | Correct before | Wrong before / proposed | Kept correct / positions | Missed | Wrong after / proposed | Correct lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Four fixed scenes | 887 | 3 / 890 | 879 / 1,600 | 721 | 0 / 879 | 8 |
| Three new generated pans | 860 | 0 / 860 | 860 / 1,200 | 340 | 0 / 860 | 0 |
| Three additional reversed scenes | 530 | 0 / 530 | 530 / 1,200 | 670 | 0 / 530 | 0 |
| All compatible comparisons | 2,277 | 3 / 2,280 | 2,269 / 4,000 | 1,731 | 0 / 2,269 | 8 |

The four fixed scenes and three pans were visible during development. The three additional scenes were held back until the center check was written. These are generated tests, and the pans are variations on one design. Every source uses H.264 CRF 23 on the fast side. The slower stream uses 27 or 36 for the first groups and 30 or 39 for the reversed group. Each group tests both phases, a change from even to odd at slow position 20, one 5% blend at that position, and 5% mixing throughout. The switch test retained 389 of 800 timings. Another 20 comparisons used unrelated pictures and 20 used a 60/24 clock mismatch with even pictures. Neither set produced a timing proposal. The clock control still has true picture correspondences.

## Exact picture results are separate

The unmodified CLI and its Rust-backed FFmpeg filter agreed in both orders on the 140 comparisons, including indices, distances, timestamps and step counts. On the 100 compatible comparisons their exact map had the following results. These figures are for deliberately difficult generated inputs.

| Group | Missed / eligible | Wrong / accepted |
| --- | ---: | ---: |
| Fixed | 1,174 / 1,272 | 27 / 125 |
| New pans | 699 / 954 | 50 / 305 |
| Additional reversed scenes | 950 / 954 | 0 / 4 |
| Total | 2,823 / 3,180 | 77 / 434 |

The diagnostic changed no exact pairs and lost none. Of its 2,269 correct time positions, **474 were blends**. Using these positions for fidelity metrics would mix different exposures. On the separate 60/24 control the original matcher found 124 of 800 pairs with zero wrong. It returned zero pairs on unrelated pictures.

## Scope and latency

The Rust probe accepts interleaved groups of thumbnail planes and clocks. It holds nine groups, or 27 thumbnails, plus temporary work for two fixed-size calls to the existing bridge. Its center decision needs four future groups, roughly 133 ms at 30 fps after the center group arrives. The first and last four positions per clip are always withheld, accounting for 800 of the 1,731 missing timings. The test compares every prefix ending at group 24 with the corresponding decisions in the full run and reverses matcher input order.

The caller supplies a known two-to-one grouping with aligned starts. The probe does not discover arbitrary offsets, rate ratios, interlaced fields or clock changes. The Python harness and existing public FFmpeg filter still process complete clips. This test does not establish real-time throughput. No release or production default changed.

## Reproduce

Check the stored evidence with Python 3.10 or newer.

```sh
python3 -B verify_phase_window.py phase-window.json
```

For the full run, use the [grid build](BLEND-GRID.md#reproduce) at this revision, with its pinned sibling grid-core source, CLI and FF variables. Use Rust 2021, Python 3.10+, NumPy, ffprobe and FFmpeg with libx264. The recorded build used rustc 1.100.1, FFmpeg 9.0.1 and NumPy 2.5.2. Encoder changes can affect the counts.

```sh
set -eu
out=$(mktemp -d)
rustc --edition=2021 --crate-name framealign_bridge --crate-type=rlib -O ../grid-core/bridge.rs -o "$out/libframealign_bridge.rlib"
rustc --edition=2021 --test --extern framealign_bridge="$out/libframealign_bridge.rlib" phase_window.rs -o "$out/unit"
"$out/unit"
rustc --edition=2021 -O --extern framealign_bridge="$out/libframealign_bridge.rlib" phase_window.rs -o "$out/phase-window"
python3 -B test_phase_window.py "$CLI" "$FF" "$out/phase-window" "$out/result.json"
python3 -B verify_phase_window.py "$out/result.json"
cmp phase-window.json "$out/result.json"
```

[Window implementation](phase_window.rs) · [Generated inputs and baseline checks](test_phase_window.py) · [Verifier](verify_phase_window.py)
