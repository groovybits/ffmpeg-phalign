# Following moving patches to check weak blends above tickers

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

The v41 research builds rejected **9 of 37** previously accepted blends on the [GOP 10 and 20 test](fresh.jsonl). All 420 correct matches survived. The [earlier experiment](../prediction/) found two blends that fooled the matcher under every encoder setting. The first was rejected in **4 of 9** encodes and the second in **1 of 9**. Both still pass on the original GOP 15 delivery.

These measurements compare v40 and v41 on the same encodes. A deliberately mixed picture is ineligible even at the correct program time. Both input orders, the standalone Rust CLI and the Rust-backed FFmpeg `framealign` filter must agree on the coordinate map. The replay checks original output samples, timing and reported distances. The verifier fails if even one correct pair disappears or a new pair appears. The native `phalign` filter and the default Beta 2 builds are unchanged.

## Two persistent blends

The first target is source 10 paired with delivery 10 in the Crew excerpt starting at 192, with 1% of the previous picture mixed in. The second is source 33 paired with delivery 28 in the Crew excerpt starting at 48, with 1% of the next picture. Indices start at zero. A rejection is the desired result in both columns.

| H.264 delivery | Source 10 | Source 33 | All wrong v40 → v41 | Correct retained |
| --- | --- | --- | ---: | ---: |
| GOP 15, up to two B pictures | accepted | accepted | 6 → 6 | 266 |
| GOP 15, B pictures disabled | rejected | accepted | 11 → 9 | 278 |
| All intra, CRF 23 | accepted | accepted | 12 → 9 | 277 |
| GOP 8 | accepted | accepted | 6 → 6 | 254 |
| GOP 60 | accepted | accepted | 7 → 7 | 262 |
| IDR immediately before | accepted | accepted | 7 → 7 | 254 |
| IDR at target | rejected | accepted | 8 → 3 | 260 |
| IDR immediately after | rejected | accepted | 9 → 8 | 253 |
| All intra, fixed QP 23 | rejected | rejected | 12 → 2 | 309 |

The [ordinary encodes](profiles.jsonl), [adjacent keyframes](adjacent.jsonl) and [fixed quantizer](qp.jsonl) repeat ten inputs at nine settings. All 2,413 correct observations survived. The 78 → 57 change includes errors outside the two targets. A repeat of the same picture under another encoding is a new observation of the same underlying event.

## Where the change helped

| Comparison | Cases | Correct / eligible, both builds | Wrong v40 → v41 |
| --- | ---: | ---: | ---: |
| [GOP 10 and 20, 48 blended positions](fresh.jsonl) | 12 | 420 / 468 | 37 → 28 |
| [GOP 12 and 24, 72 blended positions](extra.jsonl) | 18 | 402 / 702 | 30 → 27 |
| [Original multi-edit challenge](brackets.jsonl) | 36 | 682 / 1,434 | 12 → 12 |
| [Original clean controls](brackets.jsonl) | 6 | 115 / 258 | 0 → 0 |
| [Single edits at original positions](single.jsonl) | 9 | 282 / 378 | 4 → 4 |
| [Extra single edits](single.jsonl) | 16 | 568 / 672 | 8 → 7 |
| [Extra clean controls](single.jsonl) | 2 | 73 / 86 | 0 → 0 |
| [Decoded picture exchanges](cross.jsonl) | 26 | 756 / 1,058 | 15 → 15 |

Seven of the nine recovered decisions came from Bus and two from Crew. Four observations are the same Bus picture at source 29 with two donor directions and two GOP lengths. On these shifted excerpts the false acceptance rate among deliberately altered pictures fell from 37/48 (77.08%) to 28/48 (58.33%). All 48 misses of eligible originals remain. No coverage gain is implied. These tests share footage and some encoded files, so their totals should stay separate.

## Additional controls

The [new comparisons](holdout.jsonl) use GOP 9 and 18. All three excerpts were encoded unaltered and with ±1% edits at six source positions. The clean column counts how often v40 accepted the corresponding unaltered position across both planned edit directions. A missing clean match makes rejection of its altered version less informative.

| Source and start | Accepted clean / 24 | Correct retained / 234 | Wrong v40 → v41 out of 24 |
| --- | ---: | ---: | ---: |
| Crew 218 | 24 | 227 | 20 → 16 |
| Bus 49 | 24 | 219 | 17 → 17 |
| Foreman 177 | 22 | 191 | 10 → 10 |

The Crew and Bus windows overlap prior material. A development build dropped one correct Crew pair at GOP 18, and the same clean Akiyo picture in three existing controls. These examples informed the final criteria. Foreman was evaluated after the change was frozen. It showed no improvement. The evidence does not establish an accuracy rate for ordinary broadcast video.

## How the check works

A faint blend borrows pixels from a neighboring exposure at the **same screen position**. A compression error can follow a moving edge. The [shared Rust implementation](https://github.com/groovybits/framealign/blob/b2a2136c838bfcadbda6071c263409b31dfb4699/regional/normalize/program/track.rs) keeps both comparisons. It looks for the rounded one-percent contribution at the original location while tracking 16×16 patches into each neighbor. It uses the tracked errors and brightness differences to account for ordinary coding changes. A second fit also accounts for smooth temporal changes at a fixed pixel.

An initial rounding signal is required. Both fits must support the same dominant neighbor, with enough spatial support across the sampled grid. The cut, endpoints and earlier locks are outside this additional check. No ticker pixels are removed from the pictures passed to downstream filters. Motion search is limited to the current three pictures, with a sampled area bounded by 704×360 per picture and no additional lookahead. The change is opt-in and adds CPU work.

A local timing sample on four short inputs (Bus GOP 10 with the previous donor, the two target deliveries at fixed QP and the second target at GOP 15) used 6.26 CPU seconds for v40 and 8.21 for v41 across 12 CLI comparisons each. This includes child decoding. We discarded a warm-up pass and alternated build order across three measured passes during other replays. The roughly 31% increase applies to these four inputs. It is not a general throughput estimate.

## Reproduce

The [baseline](../prediction/) is frozen by digest. To audit the saved records from this directory, use Python 3.11+ with the standard library.

```sh
python3 -IB test_verify.py
python3 -IB report.py
python3 -IB ../../program/verify.py
```

For offline media replay, use the [benchmark build](../../../Dockerfile) and these paired revisions.

| Directory | Rust | FFmpeg adapter |
| --- | --- | --- |
| BEFORE | [5dbcb70](https://github.com/groovybits/framealign/tree/5dbcb70493ac5246220dc831799f144e89120154) | [89e104d](https://github.com/groovybits/ffmpeg-phalign/tree/89e104d7274f39ce4cc29f86a0fa8eb935f45a1a) |
| AFTER | [b2a2136](https://github.com/groovybits/framealign/tree/b2a2136c838bfcadbda6071c263409b31dfb4699) | [33834de](https://github.com/groovybits/ffmpeg-phalign/tree/33834de16a455d82a127c59ea723f2081c3dac7c) |

Use absolute paths for BEFORE and AFTER containing `framealign` and the linked `ffmpeg` with libvmaf. Point CACHE to a directory containing the [pinned CIF files](../../../sources.json) for Crew, Akiyo, Bus and Foreman, subject to the [source terms](../../../README.md). Install NumPy and have ffmpeg and ffprobe on PATH (9.0.1 for this run). Different encoders can invalidate the input digests. The output directory must be new. The default reserve is 16 GiB plus scratch space. Set FLOOR_GIB to adjust the reserve.

```sh
export BEFORE AFTER CACHE
sh replay.sh replay
```

The [runner](run.py) regenerates the 215 frozen comparisons and checks each against the exact v40 map. The [additional controls](holdout.py) run both versions on 18 more comparisons. The [replay script](replay.sh) also compares all 136 earlier tests and [199 per-frame quality measurements](../../program/v36/quality-ticker.json) for PSNR, SSIM and VMAF NEG against the earlier records.
