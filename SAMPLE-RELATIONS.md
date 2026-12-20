# Which pictures survived a change in frame rate and bit depth?

December 20, 2026 · [Recorded frame maps](sample-relations.json) · [Generated tests](test_sample_relation.py) · [Rust sample comparison](sample_relation.rs)

A 60 fps source converted to 30 fps kept frames **0, 2, 5, 6, 8, 11…** in one FFmpeg test. Assuming every other frame would miss one picture in three. We found two independent patterns by examining the sample values and the clocks separately.

## What changed the result

We encoded 10-bit 4:2:0 pictures in a lossless Matroska file with a millisecond clock. We then ran `fps=30,format=yuv420p` with FFmpeg 9.0.1 and encoded the result losslessly. A separate `fps=30` decode kept ten bits. We looked up every frame in that decode by its complete original bytes to get independent source positions.

1. Simple truncation and rounding found **0 of 60** output pictures. For each location in a 2 × 2 cell, the residual `4 × output − input` occupied a different interval. A bias of `[[1, 2], [3, 0]]` before shifting right by two bits, saturated at 255, explained every sample of all 60 pictures. The grid starts again at the top left of each plane.
2. Source position minus twice the output position repeated **0, 0, 1**. A new random-noise sequence reproduced both results. On that same sequence, setting `settb=1/60,setpts=N` before the fps filter gave all even positions. The sample conversion pattern stayed the same.

| Test | Source positions at the start | Sample links confirmed by the independent decode | Interior skips |
| --- | --- | ---: | ---: |
| Generated motion, millisecond clock | 0, 2, 5, 6, 8, 11 | 60 / 60 | 60 |
| Random noise, millisecond clock | 0, 2, 5, 6, 8, 11 | 60 / 60 | 60 |
| Same noise, exact 1/60 clock | 0, 2, 4, 6, 8, 10 | 60 / 60 | 59 |

The last input frame in the third test falls outside the matched interval. The report leaves it unassigned. These results depend on the converter, timestamps, build and pixel formats. A different converter, range change, scaling pass or lossy encode may erase the pattern. Sample agreement shows compatibility with a transform. It cannot establish the processing history of a lone file.

## How to read the report

The [inspector](audit_cadence.py) decodes both files at native depth, records PTS in the original time bases and asks Rust for all matching sample relations. The hash table only speeds up the search. Each hit still requires full byte equality across Y, U and V. All indices start at zero.

- `identical` means the same decoded samples at the same depth. Metadata and display transforms still need separate checks.
- For mixed depths the comparator always projects 10 bits to 8, regardless of the order of the two inputs. `truncated`, `rounded` and `grid-2x2` specify a compatible projection. `both` means truncation and rounding agree. `shift-compatible` means every low pair of bits is zero. Ties involving the grid also have separate labels.
- `repeat_after` marks consecutive outputs with the same unique source. `skipped_in_map` lists unused source pictures between adjacent uniquely mapped outputs. Reordered maps disable skip reporting. `unassigned_source` lists source positions with neither a candidate nor a supported skip.
- `ambiguous` retains every candidate. `unresolved` means that no tested relation fits. An inserted picture, a blend or a one-sample change can all have this result.
- The cadence estimate fits `floor((output × p + offset) / q)` with the input/output rate ratio p/q. It needs six unique observations per segment, a clock within 2 ms of uniform and at most four missing positions between anchors. For integer downsampling, a fallback looks for the shortest consistent cycle of 2–12 offsets varying by one, each observed at least three times. `timing_only` can narrow a search between anchors. It never changes a sample link or enters a fidelity score.

Five additional programmed rate tests located all **188 interior skips and 72 repeats** across 60→30 in both phases, 60→24, 24→30 and 30→60. In a separate phase switch, output 29 mapped to source 58 and output 30 to source 61. The inspector marked skips 59 and 60. Removing one observation from each phase in turn recovered the missing time as a hint. A conflicting observation suppressed the cycle. Flipping one bit in Y, U and V on three different pictures in a fresh encode removed exactly those three sample links. The cycle still predicted all three source times.

A duplicate source kept two candidates. An inserted picture, a blend and a one-unit chroma change remained unresolved. The H.264 CRF 30 control returned zero sample links in 48 pictures. This is a short-clip diagnostic outside both released matchers. It supplies evidence for future search and never promotes inferred pairs to the quality filters.

## Reproduce the results

From this directory, check the recorded results with Python 3.10 or newer.

```sh
python3 -B verify_sample_relation.py sample-relations.json opencv-oracle.json
```

For the full test use Rust 2021, Python with NumPy, ffprobe and FFmpeg with FFV1 and libx264. The conversion assertions target the observed FFmpeg 9.0.1 behavior. Use fresh paths. Omit `--keep examples` to discard the generated videos.

```sh
rustc --edition 2021 --test sample_relation.rs -o sample-tests
./sample-tests
rustc --edition 2021 -O sample_relation.rs -o sample-relation
python3 -B test_sample_relation.py ./sample-relation my-results.json --keep examples
python3 -B verify_sample_relation.py my-results.json opencv-oracle.json
python3 -B audit_cadence.py examples/native-source.mkv examples/native-output.mkv ./sample-relation audit.json
```

To inspect your own files, substitute the two input paths in the last command. Use trusted local progressive clips of equal, even dimensions in `yuv420p` or `yuv420p10le`, with increasing timestamps. Limits per side are 2,048 pictures and 256 MiB of decoded samples. The program uses temporary files, loads the decoded data into memory and stops above 100,000 candidate links. It needs both clips. It does not run live.

## Does the hash library change the answer?

We compared the existing Rust [Mean64](https://github.com/groovybits/framealign/blob/4d86476f08d5eec51bcb75e60a303fe0d1d35a11/mean64.rs) with [OpenCV PHash](https://github.com/opencv/opencv_contrib/blob/4.x/modules/img_hash/src/phash.cpp) on identical 32 × 32 luma samples. All 4,608 fingerprints agreed byte for byte on this build. Changing the resize from area averaging to exact linear interpolation changed 113 of 128 generated gradient hashes in OpenCV. A hash difference alone says nothing about the final pair decision.

Use an environment with NumPy and OpenCV's Python `img_hash` module for this optional comparison. We used OpenCV 4.14.0. Neither the Rust comparator nor the matcher links to OpenCV. See the [oracle results](opencv-oracle.json) and [test source](test_opencv_hash.py).

```sh
git clone https://github.com/groovybits/framealign.git hash-core
git -C hash-core switch --detach 4d86476f08d5eec51bcb75e60a303fe0d1d35a11
python3 -B test_opencv_hash.py hash-core my-oracle.json
python3 -B verify_sample_relation.py sample-relations.json my-oracle.json
```
