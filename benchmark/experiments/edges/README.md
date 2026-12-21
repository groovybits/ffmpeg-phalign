# Telling an edge halo from a blend at a cut

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

**The NTSC Bus comparison gained five clean pairs.** Three came from the 13 remaining interior warnings. Two were the surviving frames immediately before and after the five-frame deletion. The PAL variant gained three pairs. Rust and the FFmpeg filter agreed in both input orders.

## What was hiding the matches

On a moving edge, resizing can spread a little light to both sides. The [previous check](../geometry/) measured sharpness one pixel away. When the residual points almost equally toward both neighboring pictures, the new check also measures curvature two pixels away. The wider fit must leave very little evidence of either neighbor in the whole picture **and** in the detailed pixels. A directional trace still blocks this retry.

A deletion is a different problem. If pictures 21 through 25 are missing, the frame after 20 is 21 on the long deck but 26 on the short one. Averaging those neighbors can hide a blend. The new method checks three possible contributions separately on each endpoint.

* The neighboring picture on the intact side of the run
* The picture across the splice
* The adjacent picture that exists only on the longer deck

The two surviving endpoints must each be unique in both directions. Both need independent local support and must pass before the matcher can propose them. A single jump must explain the length difference. Earlier matches retain priority. The matcher never supplies invented pictures for the deletion. See the [algorithm and limits](https://github.com/groovybits/framealign/blob/1129b93bf69688ea970d2f8f394c049558c925e1/CRATE.md#at-a-single-deletion).

## Results on the original clean windows

The same MPEG-TS streams used in the prior experiment have 48 MPEG-2 frames and 43 AVC frames. The reference resizes the full 720-pixel picture. The other stream crops to 704 pixels. Both are progressive, retimed to the indicated rates. Indices start at zero.

| Source and geometry | Previous correct | Current correct | Newly recovered A → B |
| --- | ---: | ---: | --- |
| Bus 704×480 at 30000/1001 | 28/43 | 33/43 | 20→20, 26→21, 33→28, 34→29, 39→34 |
| Bus 704×576 at 25 | 33/43 | 36/43 | 1→1, 20→20, 26→21 |
| Foreman 704×480 | 16/43 | 16/43 | None |
| Mobile 704×480 | 0/43 | 0/43 | None |
| Crew 704×480 | 31/43 | 31/43 | None |

Ten NTSC Bus warnings remain at source positions 1, 2, 5, 9, 12, 14, 41, 42, 43 and 45. The two Bus variants reuse the same source. These gains cannot be extrapolated to arbitrary videos.

### Negative controls

An intermediate version incorrectly admitted an isolated 1% contribution from frame 47 at frame 46 on NTSC. Another test found a 1% contribution from deleted frame 25 at frame 26 on PAL. The retained version requires symmetry before retrying a halo and a tighter bound on the full picture at a deletion. Both failures are regression cases.

The [original 17 comparisons](original.json) and [eight regression comparisons](regressions.txt) check both builds, both directions and actual FFmpeg graphs. Each checks indices, distances, timestamps, step lengths and output pixels against the corresponding CLI. The original 17 retained all earlier coordinates, including nine that had no strict credit. [Quality checks](../geometry/quality.py) independently selected the raw pictures in the CLI and matched the graph's PSNR, SSIM and VMAF NEG records for all 33 NTSC and 36 PAL pairs.

Additional forward CLI comparisons use the entire frame map. The runner fails for any removed coordinate or addition that lacks unique, single-source credit. Across 126 distinct combinations of clip, edit, raster and scaling settings we found no lost pairs or newly incorrect pairs. The graph audit covered 25 of those combinations. Groups overlap and the numbers below refer only to their own group.

* [36 cut tests](boundaries.cli.json) cover 1%, 2% and 4% contributions from the three neighbors at both endpoints on each raster. Three **pre-existing** mistakes remain. At source frame 20, the previous and current builds accepted 4% of frame 26 in NTSC and 2% and 4% in PAL.
* [60 interior tests](interiors.cli.txt) insert 1% of the preceding or following exposure, one edit per encode, at each of the original 30 blocked positions. Across these related variants the number of correct pairs rose from 1,223 to 1,374. No altered picture earned credit.
* [16 scaling tests](scalers.cli.json) use frames 72–119 on each of the four sources, with bilinear and Lanczos scaling, with and without injected blends. All maps were unchanged. There were 319 correct of 632 eligible and 29 other accepted pairs. No broader improvement was measured here.

The two text tables contain the runner’s verified rows in test order. Columns are case name, previous correct count, current correct count and existing non-credit count. A row prints only after every comparison for the case passes. The disk reserve interrupted the runs after 6 of 8 and 47 of 60 rows. We resumed from those checkpoints using the same binaries and inputs and checked the full ordered case lists. The JSON reports in the other groups also include stream digests and added coordinates. The runner now keeps all temporary media in the system scratch directory. Choose a local scratch volume with adequate free space using TMPDIR.

Each quadrant must supply at least 8,192 detailed and 8,192 smoother pixels after removing a two-pixel rim. The 256×144 raster used by Benchmark 1.0 cannot activate either new test. Its [last measured evaluation](../geometry/delta.json) remains 8,310 of 18,936 eligible pairs. The full 397 cases were not rerun for this change. Beta 2, ordinary filter calls and live processing are unchanged.

## Reproduce

Build the two pairs separately using the [benchmark build settings](../../Dockerfile), Python 3.11+, NumPy and the same assembly FFmpeg and ffprobe. Set PRIOR and NEXT to their binary directories. Set CACHE to the folder with the four [pinned public CIF sources](../../sources.json). Review [source terms](../../README.md#sources-and-attribution). Omit --offline to retrieve missing inputs. Use an empty output directory.

| Build | Rust | FFmpeg adapter |
| --- | --- | --- |
| Prior | [724e951](https://github.com/groovybits/framealign/tree/724e9519f3a96e37a05c1d349cdfed4f2aeda8bc) | [9ce8aa6](https://github.com/groovybits/ffmpeg-phalign/tree/9ce8aa657994e4164c7433cf1e83c36db0ba7105) |
| Current | [1129b93](https://github.com/groovybits/framealign/tree/1129b93bf69688ea970d2f8f394c049558c925e1) | [3eeac91](https://github.com/groovybits/ffmpeg-phalign/tree/3eeac912ebaf5682336e397498dbd1b99cf75cf1) |

Run from this directory. Remove --forward-only and change the output filename to run the full graph audit on any extra group.

```sh
set -eu
mkdir results
set -- --prior "$PRIOR/framealign" "$PRIOR/ffmpeg" --candidate "$NEXT/framealign" "$NEXT/ffmpeg" --offline --cache "$CACHE"
for group in original regressions
do
    python3 check.py "$@" --group "$group" --out "results/$group.json"
done
for group in boundaries interiors scalers
do
    python3 check.py "$@" --group "$group" --forward-only --out "results/$group.cli.json"
done
python3 ../geometry/quality.py --candidate "$NEXT/framealign" "$NEXT/ffmpeg" --offline --cache "$CACHE"
```
