# A rounding check above a moving ticker

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

On the [fixed blend challenge](../), the v39 Rust and FFmpeg builds eliminated **one of nine** additional wrong acceptances and kept all 682 correct pairs. Eight remain, plus six inherited errors. A separate single-frame test exposed eight more false matches in both builds. These findings keep the experimental checks out of the default release.

## Ticker results

Each comparison runs the Rust CLI and the Rust-backed FFmpeg `framealign` filter in both input orders. We count a coordinate once and verify both decoded output pictures. A deliberately mixed frame is ineligible even at the right program time. A missed match is an eligible picture that was withheld. The 14 wrong acceptances are on mixed centers outside the 1,434 eligible pictures.

| Test | Comparisons | Eligible | Correct before and after | Wrong v38 → v39 |
| --- | ---: | ---: | ---: | ---: |
| [Clean windows](brackets.json) | 6 | 258 | 115 | 0 → 0 |
| [Multiple blends](brackets.json) | 36 | 1,434 | 682 | 15 → 14 |
| [One edit per original error](isolated.jsonl) | 9 | 378 | 282 | 7 → 6 |
| [Additional clean windows](isolated.jsonl) | 2 | 86 | 73 | 0 → 0 |
| [Single 1% edits at fixed positions](isolated.jsonl) | 16 | 672 | 568 | 8 → 8 |
| [Earlier fixed comparisons](../../program/#fixed-comparison) | 64 | 2,064 | 1,235 | 0 → 0 |
| [Earlier motion and edit controls](../../program/#weak-blends-after-compression) | 72 | 2,553 | 1,263 | 0 → 0 |

The 36 edited deliveries still have 752 misses. Matching precision rose from 682/697 (97.85%) to 682/696 (97.99%) while coverage held at 682/1,434 (47.56%). All earlier 136 comparison records and the [quality replay](../../program/v36/quality-ticker.json) reproduced byte for byte. Per-frame PSNR, SSIM and VMAF NEG matched direct measurements at all 199 selected positions.

### Why the rounding check helped

Consider an 8-bit picture with 1% of the previous picture mixed in. A 49-level difference moves the value by 0.49 before rounding. A 51-level difference moves it by 0.51. The output can jump by a full level. We estimate temporal contrast on the mean of both aligned pictures and measure the signed error toward each neighbor separately. The check fits a straight line to remove a smooth bias and looks for a remaining step near 50. It runs only on new ticker proposals away from the cut and endpoints. The empirical cutoff was developed on these examples. Correlated pixels prevent interpreting the score as a statistical confidence level.

This rejected source 6 paired to delivery 6 in the Crew window starting at 192, with 1% of source 5 mixed in. The same rejection survived re-encoding that edit alone. Several other errors had responses also seen in correct pictures. Lowering the threshold indiscriminately would discard useful matches.

### What did not transfer

Two of the original nine failures already disappeared on v38 when we mixed just one center at a time. The edit at Crew 33 from the previous picture and the edit at Akiyo 28 from the next picture both changed outcome. Other edits in the same encode can affect decoding or the sequence decision. This comparison does not isolate the cause. Neither disappearance counts as a fix.

After choosing the check we used the first 48 frames of Crew and Bus, changed positions 8, 17, 32 and 40 one at a time and tested both donor directions. Both builds accepted four of eight altered positions in each title. This is a stress test of exact source identity. It cannot estimate the rate of incorrect matches on ordinary broadcasts. Future changes need independent windows, including positions that the clean baseline already accepts.

## Stronger compression

With both regional and cadence recovery enabled, the shared matcher can now recheck timing at full resolution when only a weak outer thumbnail vote blocks a five-picture run or the standard sequence balance test fails. The center and immediate neighbors need clear votes. Full YUV error must favor each expected source over either adjacent time. Strong motion in both directions supplies bounded weights for a second sequence check. Each individual picture still has to pass the blend and color checks. Timing suggestions remain outside quality scoring.

The [previous 175 cases](cadence/) reproduced every correct pair with one addition and no wrong matches. Nine clean encodes improved from 118 to 119 of 432 originals. The generated 24 to 30 fps example stayed at 48/48. The [separate sweep](compression.jsonl) compares two H.264 GOP limits (12 and 250) with fixed pre-encode picture identities.

| CRF | Clean encodes | Eligible | v38 | v39 | Wrong / lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 | 4 | 192 | 78 | 78 | 0 / 0 |
| 20 | 4 | 192 | 73 | 74 | 0 / 0 |
| 23 | 20 | 960 | 358 | 359 | 0 / 0 |
| 28 | 4 | 192 | 49 | 49 | 0 / 0 |
| All | 32 | 1,536 | 558 | 560 | 0 / 0 |

The gains are the **same original picture** in two encodes of the Akiyo opening, source 38 paired with delivery 48 at GOP 12, zero-based. No additional window improved. At CRF 23, the opening still has 47 unscored originals. One confirmed picture cannot support a representative clip quality score.

We made 98 further CRF 23 deliveries with isolated edits. All 24 direct changes at source 38 were withheld, including 1–50% blends and separate plane changes. The 66 new correct observations in this group are the same intact source 38 in related encodes. Of 76 one-percent edits that changed input samples, 28 produced files identical to the unedited delivery. This can make earlier editing history unknowable. The suites overlap and include development footage. Do not add their denominators or extrapolate to general accuracy.

## Reproduce

The saved checks use Python 3.11+ and the standard library. Run in this directory.

```sh
python3 -IB ../verify.py
python3 -IB ../../program/verify.py
python3 -IB verify.py
python3 -IB verify_compression.py compression.jsonl
```

For media replay follow the [benchmark build](../../../Dockerfile) with these pairs of Git revisions in Rust, adapter order. The adapter calls the shared Rust code. Native `phalign` and the default Beta 2 executables are unchanged.

| Executable directory | FrameAlign | FFmpeg adapter |
| --- | --- | --- |
| BEFORE | [7fe17d9](https://github.com/groovybits/framealign/tree/7fe17d9f5de4d72533848f32f4689a4e88ca43dd) | [444380f](https://github.com/groovybits/ffmpeg-phalign/tree/444380f58b6f3d586db64df99a2ac0832a12fb3b) |
| AFTER | [460c6b4](https://github.com/groovybits/framealign/tree/460c6b44b0d239fbbeaebc4dfe7bb8fef883d60f) | [4af50a2](https://github.com/groovybits/ffmpeg-phalign/tree/4af50a2dc5f501e4888b2d4e63cd171c89bd9469) |

Use absolute paths to directories containing `framealign` and `ffmpeg`. Set CACHE to a directory containing the [pinned CIF files](../../../sources.json) for Akiyo, Crew and Bus under the [source terms](../../../README.md). The runner checks cached inputs offline. Use NumPy, the system FFmpeg and ffprobe (9.0.1 here) for assembly and a paired filter build with libvmaf. Changes in encoding can invalidate digest comparisons. The script defaults to a 16 GiB floor plus scratch space. The output directory must be new.

```sh
export BEFORE AFTER CACHE
sh replay.sh replay
```
