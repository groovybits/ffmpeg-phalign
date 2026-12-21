# When a change in edge sharpness looks like a blended frame

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

**17 of 30 previously blocked pairs recovered on Bus at 704×480.** The standalone Rust tool and the FFmpeg framealign filter agreed in both input orders. These are opt-in, picture-only research builds for completed files. Beta 2 and native phalign are unchanged.

## What changed

The two encodes are both 704 pixels wide. One resizes the whole 720-pixel picture. The other crops eight pixels from each side. During a pan, an edge displaced or softened by resampling can look like a trace of a neighboring frame. A correct time offset alone cannot settle which picture was encoded.

The new check considers only the original pair of indices carrying a motion-consensus warning on both sides. The two ends must independently agree on a centered crop to within a quarter of a pixel, and the crop must remove at least 75% of the squared luma error. The Rust matcher repeats its mixture, replay and color checks on the overlap. It then estimates how much of each neighbor is still visible after accounting for levels, edge position, horizontal scale and sharpness. Both the whole picture and its detailed regions have to pass. A weak or unstable estimate keeps the warning. See the [algorithm and bounds](https://github.com/groovybits/framealign/blob/724e9519f3a96e37a05c1d349cdfed4f2aeda8bc/CRATE.md#automatic-picture-normalization-for-sparse-maps).

## Results and limits

These progressive pictures are retimed to NTSC or PAL rates for MPEG-TS. The reference has 48 frames. The AVC version omits source frames 21–25, leaving 43 exact targets. The streams start at 3 and 7 seconds. Indices start at zero.

| Clean crop test | Prior | Current | New incorrect or lost |
| --- | ---: | ---: | ---: |
| Bus 704×480 at 30000/1001 | 11/43 | 28/43 | 0 |
| Foreman 704×480 | 16/43 | 16/43 | 0 |
| Bus 704×576 at 25 | 11/43 | 33/43 | 0 |
| Mobile 704×480 | 0/43 | 0/43 | 0 |
| Crew 704×480 | 31/43 | 31/43 | 0 |

On the first row, 13 of 30 warnings remain. Source indices 20 and 26 beside the edit were outside the 30. The PAL variant uses the same Bus pictures. These tests do not measure interlaced recovery or general broadcast accuracy.

### Why the first attempt failed

An exploratory version recovered all 30 on clean Bus but accepted five new blends when seven source pictures contained 2% of an adjacent exposure. The affected source positions were 2, 9, 16, 34 and 45. We discarded that version. The 1% and 4% variants also exposed errors. These pilot observations explain the extra checks. Only the prior and retained builds are pinned below.

* [17 comparisons and every added coordinate](checks.json) cover four sources, both sizes, holds, repeated material and 61 injected mixtures across variants. No earlier pair disappeared and every addition earned strict credit. Nine pre-existing outputs still lack credit. The variants share footage. Do not pool them as independent observations.
* A separate [60-case spot check](isolated.json) mixed 1% of the preceding or following picture into each of the 30 target positions separately. The forward CLI added no match at the altered coordinate relative to the prior build. This check concerns only the edited coordinate. Use the optional sweep below for a stricter two-build, two-order CLI and graph test.
* [Full benchmark delta](delta.json) shows identical coordinates on 181 development and 216 evaluation cases. The latter still has 8,310 correct of 18,936 eligible (43.88%) and 8,310 of 8,446 accepted (98.39%). There are still 83 mixtures, 50 repeats without unique credit and three one-frame slips. The 74 earlier [normalization controls](../normalize/controls.json) also retained their totals.
* [Downstream verification](quality.py) compared PSNR, SSIM and VMAF NEG records on both clean Bus variants. All 28 and 33 matched rows respectively agreed with the metrics on the original decoded pictures selected by the CLI. Corrected thumbnails stay inside the matcher. Quality on skipped frames is unknown.

## Reproduce

Build the pairs in separate directories with the [benchmark build settings](../../Dockerfile). Keep the same encoder and ffprobe on PATH. Use Python 3.11+ and NumPy. Review [source terms](../../README.md#sources-and-attribution) and the [pinned manifest](../../sources.json). The scripts use only Bus, Foreman, Mobile and Crew for the small matrix. Omit `--offline` to retrieve missing public inputs. Keep originals outside Git. Choose unused output names.

| Build | FrameAlign | FFmpeg adapter |
| --- | --- | --- |
| Prior | [844be30](https://github.com/groovybits/framealign/tree/844be3054c88c192d7593930e04b31f2d048f723) | [c043a76](https://github.com/groovybits/ffmpeg-phalign/tree/c043a76e26b304135cf944eb980d7fbb48a1428f) |
| Current | [724e951](https://github.com/groovybits/framealign/tree/724e9519f3a96e37a05c1d349cdfed4f2aeda8bc) | [9ce8aa6](https://github.com/groovybits/ffmpeg-phalign/tree/9ce8aa657994e4164c7433cf1e83c36db0ba7105) |

From this directory, set PRIOR, NEXT and CACHE to the two binary directories and the source directory.

```sh
python3 check.py --offline --cache "$CACHE" \
    --prior "$PRIOR/framealign" "$PRIOR/ffmpeg" \
    --candidate "$NEXT/framealign" "$NEXT/ffmpeg" --out run.json
python3 quality.py --offline --cache "$CACHE" --candidate "$NEXT/framealign" "$NEXT/ffmpeg"
```

[The comparison](check.py) runs each build in both input orders. It checks the CLI against actual FFmpeg output, including indices, timing, distances, steps and decoded bytes. It requires every new pair to be unique and correct, all earlier pairs to remain, and unrelated warnings to stay in place. To repeat with each isolated edit, add `--sweep` to the first command and use a different output filename. For the broader comparison use [the normalization runner](../normalize/run.sh) with the two directories above and the complete non-reserve cache. Encoding differences can affect decisions.
