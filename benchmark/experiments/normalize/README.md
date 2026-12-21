# Recovering clean frames and comparing altered pictures

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

**282 additional correct frame pairs on the 216 evaluation comparisons.** The earlier matcher returned 8,028 of 18,936 eligible pairs. This build returned 8,310. Every prior coordinate remained. We checked the new coordinates against the same edit lists and found no new mistakes. Six more comparisons returned at least one pair. These are results for [Benchmark 1.0](../../README.md) with picture input alone, including the same seven evaluation sources. They do not estimate performance on arbitrary video.

[Prior results](../../RESULTS.md) · [Added coordinates and totals](delta.json) · [Controls](controls.json) · [Transport](transport.json) · [Rust source](https://github.com/groovybits/framealign/tree/844be3054c88c192d7593930e04b31f2d048f723) · [FFmpeg pin](https://github.com/groovybits/ffmpeg-phalign/tree/c043a76e26b304135cf944eb980d7fbb48a1428f)

## What improved

| Evaluation only | Beta 2 | Earlier regional | This regional build |
| --- | ---: | ---: | ---: |
| Unique correct pairs | 7,932 | 8,028 | 8,310 |
| Coverage of 18,936 eligible | 41.89% | 42.40% | 43.88% |
| Strict precision | 98.31% | 98.33% | 98.39% |
| Accepted pairs | 8,068 | 8,164 | 8,446 |
| Eligible pairs missed | 11,004 | 10,908 | 10,626 |
| Empty comparisons among 178 with unique targets | 60 | 60 | 54 |
| Complete comparisons with no other output | 15 | 15 | 15 |

The gain over the earlier regional build is 1.49 percentage points using unrounded counts. The same 136 accepted pairs still lack strict credit. They include 83 mixtures, 50 valid but nonunique repeated copies and three pictures one frame off. There were no accepted foreign pictures. The [quiet timing veto](../quiet/) remains a diagnostic.

The separate 181 development comparisons gained 408 correct pairs with no losses or new errors. Across all 397 comparisons there were 794 CLI versus FFmpeg checks on the new build, two per case.

Only two operations changed on evaluation. Each column below has 120 eligible pairs per source. Previously all twelve cells were empty.

| Source | Changed levels and saturation | Added logo and ticker |
| --- | ---: | ---: |
| Crew | 23 | 46 |
| Foreman | 40 | 42 |
| Active portrait | 59 | 72 |
| Container | 0 | 0 |
| News | 0 | 0 |
| Quiet landscape | 0 | 0 |
| Total of 720 each | 122 (16.94%) | 160 (22.22%) |

Half the sources here still yield nothing for these recipes. Neither the 3:2 repeat test nor the interlacing and rate conversions improved. Correlated transcodes of a few sources can amplify apparent gains. The earlier reports were known before development. Neither reserved source was opened.

## A seven-frame regression

The [moving weak echo](../quiet/check.py) exercise mixes 12% of the following picture into selected centers before H.264 encoding. The earlier multi-region warning withheld all nine locks numbered 32–40. Only 34 and 38 were altered in that span. We found weaker, spatially uneven echoes of neighboring motion at the seven clean centers. Prediction can carry such residue, although the image evidence alone cannot identify which encoder operation caused it.

The new check uses newly changing edges whose opposite temporal neighbor agrees with the current exposure. It looks for a strong, consistent imprint in brightness and color before and after a suspect lock and a much weaker, uneven one at the center. A steady clock and nearly continuous locks at the same offset are required. It only cancels this multi-region warning. Other exclusions still apply.

**Restored 32, 33, 35, 36, 37, 39 and 40. Still withheld 34 and 38.** Across this separate clip, all 92 unique targets were recovered, up from 85. The matcher still accepted 24 other mixtures elsewhere in the clip. This control is outside the 18,936-pair denominator.

## How automatic normalization works

On a sparse map of two short, steady-rate decks, eight samples near both ends estimate one transform. The choices are common levels and contrast, a mask for persistent edge graphics, or a centered horizontal aperture. The mask can remove up to 40% of the comparison grid. For a crop, both ends must choose the same margin and side with a clear advantage over resizing alone. A proposed transform never supplies a frame number.

A 24×16 luma signature competes with all pictures on the opposite deck. The center and its two immediate neighbors each need unique reciprocal support. At full resolution the remaining field must have enough motion, low residual noise and little evidence of a neighboring exposure. A signed timing bias across the run or a short cadence can suppress this retry. An early implementation passed the recurring-blend checks and accepted two isolated blends in a new control. We now also withhold weak temporal shifts when all three planes independently favor the same exposure. At least three qualifying centers must agree on an offset within five ticks. This is a heuristic. Sparse, localized and heavily compressed mixtures remain a risk.

The retry is part of the existing opt-in regional pass. The default CLI, native phalign and suite release stay unchanged. Inputs here are equal-size limited-range 8-bit YUV420p with 12–256 pictures per side and at least 96×64 pixels. See [exact bounds](https://github.com/groovybits/framealign/blob/844be3054c88c192d7593930e04b31f2d048f723/CRATE.md#automatic-picture-normalization-for-sparse-maps). No HDR conversion is inferred. Prior locks, ordinary additions and earlier mixture and chroma vetoes retain priority. All reported distances use original whole-picture hashes.

* [74 development controls](controls.json) gained 2,102 correct pairs with zero losses or new nonunique or incorrect pairs. The earlier 461 non-credit outputs across these deliberately difficult controls remain. These checks include variants of the same clips and informed the design. Keep them separate from the main evaluation.
* The [44 quiet-scene checks](../quiet/) changed only on the targeted weak echo control. Separate [motion cases](https://github.com/groovybits/ffmpeg-phalign/blob/27f1cfb7a2287a58df4ec55cd24cd4199ebaaff2/crate-test/multi_verify.py) in the fresh and novel groups preserved the prior maps over 56 comparisons, three modes and two orders (336 candidate graphs).
* [704×480 MPEG-TS](transport.json) with differing active widths and a five-picture edit improved from 5 to 11 of 43 on Bus and stayed at 16 of 43 on Foreman. No incorrect coordinates. On Bus, 30 proposals hit earlier vetoes. The earlier known-crop control recovered all 43 on each. The next experiment is to compare evidence for mixtures before and after aligning the active aperture.
* [Downstream check](downstream.py) compared per-frame PSNR, SSIM and VMAF NEG in the graph with the same metrics on the raw original pictures selected by the CLI. All 118 levels and 117 ticker records agreed on Bus. The quality filters still see the changed picture. A score on a selected subset says nothing about skipped frames.

## Reproduce

Use the [local build settings](../../Dockerfile) for both rows. Keep the same system FFmpeg and ffprobe on PATH for assembly. The [benchmark image](../../RUNS.md) retains the original Beta 2 comparison. To test this change, build the following two pairs into separate directories, each containing framealign and ffmpeg. The same package version is used for both research revisions.

| Build | Rust | FFmpeg adapter |
| --- | --- | --- |
| Prior | [bf1836d](https://github.com/groovybits/framealign/tree/bf1836d051a37999611fb9af6cfc54f02fc61812) | [fbbb9db](https://github.com/groovybits/ffmpeg-phalign/tree/fbbb9db444dd13072fe54c00e3837e1397060b9f) |
| Candidate | [844be30](https://github.com/groovybits/framealign/tree/844be3054c88c192d7593930e04b31f2d048f723) | [c043a76](https://github.com/groovybits/ffmpeg-phalign/tree/c043a76e26b304135cf944eb980d7fbb48a1428f) |

From this directory, use Python 3.11+ and NumPy. For the smaller controls only, the first command downloads the two public development sources if needed. For the complete offline run, prepare the 13 non-reserve sources under their [manifest filenames](../../sources.json), including permitted local Crowd copies. Follow the [source terms](../../README.md#sources-and-attribution). Keep footage out of Git.

```sh
python3 controls.py --prior "$PRIOR/framealign" "$PRIOR/ffmpeg" \
    --candidate "$NEXT/framealign" "$NEXT/ffmpeg" --out control-run.json
sh run.sh "$PRIOR" "$NEXT" "$CACHE" results
```

[Each run](../../compare.py) verifies CLI and FFmpeg indices, times, distances, steps, gap reports and both output pictures in both input orders. The [comparison](delta.py) requires the same decoded frame digests, lineage and clocks across builds. It checks prior pair inclusion and requires every extra pair to contribute to strict correctness. The published comparison reuses the earlier complete run after those checks. One direction contributes to totals. Encoder changes may alter the decoded pixels and scores.
