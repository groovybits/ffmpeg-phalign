# When timing agrees but the picture has changed

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/) · December 20, 2026

A video can have the right sequence of events while individual pictures contain material from two exposures. The new trace records possible offsets separately from the pictures sent to a quality filter. It is off by default. **No new picture enters scoring.**

## Try it

Build the [paired research versions](BRIDGE.md#reproduce-the-build). Set `CLI` and `FF` as shown there. The published bridge.10 CLI and stock FFmpeg lack these options. Use two short limited-range 8-bit YUV420P videos. The FFmpeg batch accepts up to 2,048 frames per input and 268,435,456 pixels across both inputs. The commands below use new output files.

```sh
"$CLI" --phash mean64 --temporal --sadd --check-mixes --recover-overlays \
  --relock --texture --blend-guard --context --guard-replays --guard-chroma \
  --trace-gaps reference.mkv delivery.mkv -o review.json
"$FF" -nostats -v info -i reference.mkv -i delivery.mkv -filter_complex \
  '[0:v][1:v]framealign=relock=1:texture=1:blend_guard=1:context=1:guard_replays=1:guard_chroma=1:trace_gaps=1[r][c];[c][r]libvmaf=log_fmt=json:log_path=quality.json[out]' \
  -map '[out]' -f null -
```

Read `gap_hints.fields` and `gap_hints.rows` in the JSON, or `gap_hint` lines marked `scored=0` in the log. Frame numbers start at zero. Use each side’s original time base for logged PTS. A run with no scored pair can still contain hints and the CLI can exit with status 2. There is no quality score for an empty map. Native `phalign` remains a separate comparison.

## What the trace measures

The [Rust matcher](https://github.com/groovybits/framealign/blob/bd35e5d2eec6192c0db0a70baea6222651fa839d/trace.rs) keeps the existing map fixed. It compares seven-frame sequences of 8 × 8 gray, Cb and Cr grids, with competing offsets up to 96 ticks in either direction. For more distant shots it can also search within 12 ticks of a unique scene link. It excludes detected recurring shots and windows that cross a detected cut. It requires reciprocal winners at three consecutive centers, compatible order and motion, an ambiguous position on each side and a center hash distance of at most eight bits. A hint never establishes another hint.

With stable input clocks at a 2:1 ratio, the probe tests both sampling phases. One offset must win on both sides at two thirds or more of the slow centers with full windows. A conflicting scored pair vetoes the offset. This is a fixed-rate batch experiment. A local change in cadence, a short clip or a missing clock can defeat it. An offset alone cannot locate every deleted or blended frame.

| Field | Interpretation |
| --- | --- |
| `scope` | 0 with no anchor, 1 before the first, 2 after the last, 3 inside the map |
| `scene_peer` | The scene analysis linked the shots across inputs |
| `left_step`, `right_step`, `run` | Spans and run length on the combined review path, separate from the steps of scored pairs |
| `center_sad`, `ring_sad` | Absolute differences summed over the strongest moving 8 × 8 tile and its neighbors in the 32 × 32 thumbnail |
| `phase_milli` | Estimated residual along the local motion direction in thousandths of a sampled step. Zero motion has a sentinel of 1,000 |
| `tier` | Ordinal evidence from the tile, its neighborhood and the whole picture. Even tier 4 admits mixtures |

## Results on generated inputs

[Regenerate](test_gap_trace.py) · [Recorded maps](gap-trace.json) · [Independent recount](verify_gap_trace.py) · [Prior experiment](PATCH-MOTION.md)

The 86 comparisons include the previous 30 cases. Both input orders count once. Identity comes from generated source labels before encoding. An eligible picture occurs exactly once on each side. Modified pictures have no exact partner. Reordered shots can contain unique pictures that a single monotone map cannot recover together. The totals count observations across repeated encodes and edits. They do not estimate the frequency of failures on broadcast material.

| Output | Correct | Modified accepted or suggested | Wrong time | Ambiguous copy | Eligible missed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rust CLI and Rust-backed FFmpeg, enhanced profile | 1,689 | 75 | 16 | 49 | 1,977 of 3,666 |
| Native PHAlign, window 32 with SADD | 521 | 16 | 0 | 65 | 3,145 of 3,666 |
| Additional unscored hints | 999 | 79 | 4 | 7 | — |

The accepted map was unchanged against bridge.10 on these comparisons. Its 91 wrong pairs among 1,829 emitted remain a problem. The 999 correct hints cover 265 distinct source positions. Fourteen of the 217 tier-4 hints pointed at modified pictures. Keep all hints out of quality metrics.

* On 12 clean half-rate conversions, 73 of 416 eligible pairs scored and 216 additional positions were correctly hinted across 160 distinct source positions. There were no wrong hints. Twelve disjoint half-rate controls and four clips with only a changed clock produced no hints.
* On eight half-rate conversions with 5% blends, the same procedure suggested 135 clean positions and **34 modified pictures**. Ten other modified pictures were already in the scored map. This is a direct counterexample to treating timing as picture identity.
* A rotating subject sampled at disjoint instants at the same frame rate produced 14 wrong scored pairs and two wrong hints in one encode. A different revolution looked similar. An inserted 112-frame section yielded 43 correct hints across two encodes. No hint came from the replay, swap or unrelated controls. The scored map still included 44 ambiguous replay positions.

## Does a larger neighborhood help?

[Probe](https://github.com/groovybits/framealign/blob/bd35e5d2eec6192c0db0a70baea6222651fa839d/region_check.rs) · [Inputs](test_neighborhood.py) · [Measurements](neighborhood.jsonl)

A second test inspects fixed positions 18–42 in 28 comparisons, regardless of match status. It compares a tile with its clipped 3 × 3 neighborhood and the whole thumbnail. The residual noise estimate uses up to five quieter tiles of similar texture. At 128 × 72, pointer frame 22 at CRF 28 had the same center SAD of 1,084 with and without a weak blend. The surrounding SAD changed from 6,388 to 6,389 and the estimated phase changed from 25 to 39. Neither observation cleared the regional noise check.

At a regional vote of at least three, the fine tile alone passed 113 clean and 20 modified positions. Including its neighbors passed 107 clean and 19 modified positions. That small reduction in errors also cost clean observations. The 128 × 72 grid remains a separate experiment. Each record stores the scene, edit, CRF and observations. Each observation gives the frame, clean indicator and results at both resolutions. Results are tile index, noise estimate, tile vote, neighborhood vote, whole vote, phase, center SAD and ring SAD.

## Reproduce

The recount needs Python 3.10+ and the repository files only. Video regeneration needs NumPy, FFmpeg with libx264, ffprobe and the paired binaries. The optional `--baseline` argument to `test_gap_trace.py` accepts the previous bridge.10 CLI. Encoder and scaling versions can affect individual results. Use a fresh destination for each run.

```sh
python3 -B verify_gap_trace.py
python3 -B test_gap_trace.py "$CLI" "$FF" new-trace.json
rustc --edition=2021 -O ../framealign-core/region_check.rs -o region-check
python3 -B test_neighborhood.py ./region-check new-region.jsonl
python3 -B verify_gap_trace.py new-trace.json new-region.jsonl
```

The harness checks both input orders, original timestamps, distances, cadence and the actual decoded bytes sent by FFmpeg. It checks the CLI with tracing disabled and enabled and also compares the forward filter output with tracing disabled. To test the downstream VMAF boundary directly, use the [insert demo](test_trace_vmaf.py) with libvmaf enabled.

```sh
python3 -B test_trace_vmaf.py "$CLI" "$FF" trace-demo
```

On the recorded CRF 37 example, only seven pairs scored. The 42 hints stayed out. All per-frame and pooled metrics agreed with tracing disabled and enabled. The [separate VMAF example](VMAF-DEMO.md) exercises a different, easier edit with 136 shared pictures.
