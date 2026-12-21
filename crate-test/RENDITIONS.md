# Checking picture alignment on encoded excerpts

These scripts compare the Rust executable and the FFmpeg filter in both input
orders. They create each delivery from known source positions before compression,
so a passing score requires the expected source and delivery indices. No quality
score, previous program's decision or filename serves as ground truth.

## Running locally

Use Python 3 with NumPy. Put a full FFmpeg and ffprobe on PATH, with FFV1,
libx264, libx265, libvpx-vp9, libsvtav1, prores_ks and mpeg2video enabled.
The measurement used Python 3.14.7, NumPy 2.5.2 and FFmpeg 9.0.1. Each test
build directory needs a framealign executable and an ffmpeg executable with
the framealign filter, regional recovery, gap tracing, FFV1 and H.264 decoding.
Run without Python optimization so assertions stay active.

Supply raw, planar, 8-bit YUV 4:2:0 excerpts that you have permission to test.
Use identifiers s01 through s15, each with a file named a.yuv. For the small
inputs use 192 pictures at 320×180. For the HD inputs use 48 pictures at
1280×720 for s02, s04, s06, s09 and s12. The reference clock is 24 fps.
For example, extract the small excerpt for one source with the command below.
Change the identifier for each source. Use frame indices 448 through 495
and scale to 1280×720 for the HD group. Set INPUT to a local video.

```sh
umask 077
mkdir -p "$SMALL/s01"
ffmpeg -nostdin -n -v error -protocol_whitelist file,pipe -threads 1 \
  -i "$INPUT" -map 0:v:0 -an -filter_threads 1 \
  -vf 'trim=start_frame=224:end_frame=416,scale=320:180:flags=area' \
  -fps_mode passthrough -pix_fmt yuv420p -f rawvideo "$SMALL/s01/a.yuv"
```

Use absolute paths in SMALL, HD, BASE and NEXT. Run in the directory containing
the scripts. Keep the work directory private. It contains encoded clips,
fingerprints and pair lists. The same cache must be used for both builds.

```sh
set -eu
umask 077
export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
work=$(mktemp -d)
measure() {
    python3 -B rendition_matrix.py "$SMALL" "$1" "$work/cache" "$work/$2/small"
    python3 -B rendition_matrix.py "$SMALL" "$1" "$work/cache" "$work/$2/time" --vfr
    python3 -B rendition_matrix.py "$HD" "$1" "$work/cache" "$work/$2/high" --hd
}
measure "$BASE" control
measure "$NEXT" candidate
python3 -B rendition_report.py "$work/control" \
    --small "$SMALL" --high "$HD" --cache "$work/cache"
python3 -B rendition_report.py "$work/candidate" --baseline "$work/control" \
    --small "$SMALL" --high "$HD" --cache "$work/cache"
```

For a focused rerun add `--case s01` to both SMALL commands and omit the HD
command. Use a new work directory for a new experiment. A single source can
also exercise all 13 fixed-rate recipes with `--quick`. A report summarizes
the completed trials it finds. Confirm the expected count before comparing.

## Coverage and checks

* The full layout yields 95 fixed-rate 320×180 cases, 30 variable-rate
  320×180 cases and 20 fixed-rate 1280×720 cases. Each of 145 deliveries
  runs in both directions in both programs. Scores count each delivery once.
* All 15 sources cover H.264 closed GOP with B pictures, H.264 open GOP in
  fragmented MP4 with two cuts, MPEG-2 top-field-first transport stream with
  repeats and two variable-rate streams. The latter preserve source timing
  as the selection changes from 24 to 12 to 16 to 24 fps, offset by 83 ms.
* The five expanded sources also cover HEVC Main 10, VP9, AV1, all-intra
  ProRes, low-delay H.264 transport stream, H.264 scene detection, mixed
  cadence at a fixed delivery rate, weak chroma and YUV edits, and MPEG-2
  bottom-field-first. HD covers H.264 closed and open GOP, chroma edits and HEVC.
* GOP targets span 1, 12, 15, 24, 36, 48, 60, 72, 96 and 120 pictures.
  The JSON includes measured keyframe spacings, I/P/B counts and field flags.
  Interlaced coding uses progressive source pictures. Converting the sources
  to Main 10 and ProRes does not supply native HDR or 10-bit source material.
* Each delivery is probed for frame count, timing and format. H.264 in MKV
  goes directly to both programs. For other formats the full FFmpeg decodes
  the delivery to 8-bit YUV 4:2:0 and writes those pictures losslessly with
  FFV1 in MKV at the delivery rate. This normalizes timestamps to zero for
  those constant-rate streams. The test covers decoded picture alignment.
  Only the directly ingested formats exercise the test build's demuxer.
* The harness compares indices, Hamming distances, matched steps, timestamps,
  gap hints and emitted pixel bytes across programs. It also checks symmetry
  of the pair and initial-withheld lists on swapping inputs. A mismatch
  aborts the run. Differential reporting rejects even one lost correct pair,
  new ineligible pair or changed distance on a retained pair.

## Reading the metrics

Eligible positions have an unedited source picture with a unique source index
in the delivery and unique raw and decoded frame bytes on their respective
sides. Coverage is correct pairs divided by eligible positions. Zero eligible
positions means coverage is undefined. The 59.94 fps repeat-only stream is
such a case.

The local edit tests blend the next source into a central rectangle
covering roughly 40% of the image. Chroma edits mix 17% on U and V only.
Faint edits mix 5% on Y, U and V. Every nineteenth target stays unmodified,
and any edit that leaves all bytes unchanged is excluded from the edited count.
An accepted edit at the right position counts as accepted_modified even if
compression later hides it. Other repeated or byte-identical positions count
as ambiguous. A wrong source index counts as off_time. These categories are
disjoint. Timeline accuracy alone can hide accepted edits and repeats.

The initial_withheld audit classifies the early stage's rejected pairs against
authored positions. It does not simulate what a complete second run without
that stage would accept. Edited frames and overlapping excerpts make this a
stress test. Its pooled percentages do not estimate a general video error rate.
## One-picture restoration

For each newly rejected edited picture, replace just that picture with its
unmodified source, then encode again with the original delivery settings.
Run both builds and both input orders. A refusal on the now-clean picture
fails the check. The report also flags lost valid matches or new ineligible
acceptances anywhere else in the re-encoded delivery.

```sh
python3 -B rendition_restore.py "$work/control" "$work/candidate" \
  "$BASE" "$NEXT" "$work/cache" "$SMALL" "$HD"
```

After tightening the rule, run the matrix under a fresh build label. Add
`--targets "$work/candidate"` to include every previously changed picture
even if the new build accepts the original edit.

```sh
measure "$TIGHTER" revised
python3 -B rendition_restore.py "$work/control" "$work/revised" \
  "$BASE" "$TIGHTER" "$work/cache" "$SMALL" "$HD" \
  --targets "$work/candidate"
```

The pre-encode check verifies only the target picture differs. Predictive
encoding can propagate that change to other decoded pictures. The report
counts those differences. This is a regression check on selected cases.
It does not replace a fresh set of unseen samples.

## Focused checks

A partial run must be scored against exactly the same baseline deliveries.
Use a fresh result directory. For example, to retest two affected cases along
with constant-rate H.264 counterparts and both small variable-rate profiles
for their source titles, select the corresponding identifiers and profiles.

```sh
python3 -B rendition_matrix.py "$SMALL" "$TIGHTER" "$work/cache" "$work/focus/small" \
    --case s06 --profile avc_closed --profile avc_faint
python3 -B rendition_matrix.py "$HD" "$TIGHTER" "$work/cache" "$work/focus/high" \
    --hd --case s12 --profile avc_closed --profile avc_chroma
for ident in s06 s12; do
    python3 -B rendition_matrix.py "$SMALL" "$TIGHTER" "$work/cache" "$work/focus/time" \
        --vfr --case "$ident"
done
python3 -B rendition_report.py "$work/focus" --baseline "$work/control" --subset \
    --small "$SMALL" --high "$HD" --cache "$work/cache"
python3 -B rendition_restore.py "$work/control" "$work/focus" \
    "$BASE" "$TIGHTER" "$work/cache" "$SMALL" "$HD" --targets "$work/candidate"
```

The selection measures eight deliveries. The small and HD excerpts come from
different intervals, so the small variable-rate run for the HD source is a
different passage. Only the one-picture restorations re-encode exactly the
same excerpts at the same settings. Include every earlier changed delivery
when using `--targets`. A missing changed delivery fails the audit. The
`scope` field distinguishes measured deliveries from those left untested.
Never report the earlier full-matrix scores as new measurements for a subset.

When using `--targets`, the restoration report's `totals.removed` counts
the union of removed positions in either comparison. Use the differential
matrix report's `change` object for changes attributable to the current build.
