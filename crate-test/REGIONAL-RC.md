# Regional recovery for repeated and altered pictures

Ensomnia Labs · December 21, 2026 · Opt-in research for RC1

[FrameAlign source](https://github.com/groovybits/framealign/tree/af41b18e48963e41108c8b245c71f23645575429) · [FFmpeg adapter](https://github.com/groovybits/ffmpeg-phalign/tree/1e2709ddef3c8821150b4c63f0053752ffa89020) · [Machine-readable scores](regional-results.json) · [Beta 2 control](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.2)

[Follow-up on the 37 withheld pairs and the new stress failures](CADENCE-RC.md)

## What transferred to both programs

The frozen H.264 comparisons gained **107 unique, correct pairs** over the released map. That closes 29.6% of the 361 misses and raises coverage from 80.88% to 86.55%. Picture-only search accounts for 92 of the 107. Shared presentation times reproduced the remaining 15 exactly. These sources start on the same clock, so this test cannot isolate a benefit from sound.

The [earlier search](ACTIVITY-REPLAY.md) reached 1,671 correct pairs (88.51%) but also proposed 11 additional ambiguous pairs. Screening motion and local color kept all 144 proposed correct additions on that set at first. Broader testing found 60 additional altered pictures across the original 198 chroma controls. Requiring nearby motion on the locked path stopped those errors. We then found seven further altered additions on a new 12-case blend test. Screening a picture's residual against motion before and after it caught those seven. The final checks withhold 37 correct experimental additions on the frozen set. They preserve all released pairs, including pre-existing errors.

## Results

Each row counts unique eligible source positions once after running both orders. Coverage is correct divided by eligible. An altered picture, a repeated source ID and a wrong-time pair cannot earn credit. The final column lists such accepted positions in that order. They all came from the released map. The rows reuse sources and should be read separately.

| Generated comparisons | Eligible | Beta 2 | Picture | With sound | Shared clock | Existing altered / repeated / wrong time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 24 frozen | 1,888 | 1,527 | 1,619 | 1,634 | 1,634 | 17 / 12 / 0 |
| 10 short repeats and marked takes | 854 | 621 | 670 | 670 | 670 | 0 / 20 / 0 |
| 24 further replay and mark controls | 1,972 | 1,618 | 1,755 | 1,755 | 1,755 | 16 / 31 / 0 |
| [72 deliveries](DELIVERY72.md) | 8,264 | 6,462 | 6,544 | 6,592 | 6,592 | 179 / 40 / 0 |
| 12 short and long blends | 654 | 601 | 621 | 621 | 621 | 167 / 0 / 0 |
| 198 chroma and cadence stress cases | 6,844 | 3,707 | 3,708 | — | 3,708 | 2,422 / 78 / 155 |
| 72 same-origin variations | 900 | 688 | 688 | — | 688 | 2,415 / 0 / 0 |

- The shared Rust matcher supplies the CLI, FFmpeg `framealign` and the video lane of `avalign`. Native `phalign` remains separate. The tests compare pair positions and distances, step lengths, source timestamps, gap coordinates, veto counts and decoded output bytes. The chroma matrix checks graph parity on every addition. It has no audio track. The other five sets also test audio output when the constant offset is reliable, and abstention when it is unknown.
- The [marked-take audit](regional_marks.py) kept all 24 correct additions that a regional activity veto would have discarded. One was on Needle and 23 were on Parallax. No extra ambiguous positions were accepted. Eight existing ambiguous positions on the two five-frame insertions remain. Resolving previous decisions requires a separate test of removing pairs safely.
- The 24 frozen comparisons also gave the same counts with conditional file recovery. All 3,204 eligible pictures on 30 dedicated file-recovery controls passed in both orders without extras. The combined [FFmpeg pixel-limit test](https://github.com/groovybits/videobench/blob/937c0ab7c748dc7861ff89888e59401b2bfecbf6/tests/suite/combined_pixels.py) exercises both batch filters independently of the new scoring mode.
- The 12 blend controls replace either 64 or seven positions with 5%, 15% or 25% of the following frame. The extra 72 color controls trim the original reference to start at the same instant as its delivery. None of these tests establishes general accuracy on unseen footage. We used the stress results during development. The baseline still accepts many edited pictures. Further testing needs new source material, independent clocks, cadence changes and real edits before enabling recovery by default.

## Repeat the comparison

Use Python 3.11 or newer, NumPy and a general FFmpeg with libx264 and FFV1 plus ffprobe on PATH. The measurements used Python 3.14.7, NumPy 2.5.2 and FFmpeg 9.0.1. Build Beta 2 separately using its [source instructions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.2/RELEASE.md#repeat-the-tests). Point CLI13 and FF13 at that CLI and patched FFmpeg. Use a separate checkout of each source revision linked above for CORE and FILTER. Build the candidate with `cargo build --release --locked --manifest-path "$CORE/Cargo.toml"` and `sh "$FILTER/build-bridge.sh" "$CORE"`. Set CLI14 and FF14 to the resulting executables. Run from this crate-test directory. The fixture files are generated locally. A different codec build can change the measured counts.

```sh
set -eu
export FRAMEALIGN_FFMPEG="$FF14"
python3 -B regional_verify.py "$FILTER" "$CLI13" "$CLI14" "$FF14"
python3 -B regional_verify.py "$FILTER" "$CLI13" "$CLI14" "$FF14" --group frozen --file-recovery
python3 -B delivery72_verify.py "$FILTER" "$CLI13" "$CLI14" --baseline-ffmpeg "$FF13" --graphs "$FF14" --strict-baseline
python3 -B regional_blends.py "$FILTER" "$CLI13" "$CLI14" "$FF14"
python3 -B regional_chroma.py "$FILTER" "$CLI13" "$CLI14" "$FF14" "$FILTER/chroma-guard.json"
python3 -B "$FILTER/test_file_recovery.py" "$FF14" "$CLI14" --regional
python3 -B "$FILTER/test_regional_bounds.py" "$FF14" "$CLI14"
```

The [activity audit](ACTIVITY-REPLAY.md#reproduce) builds the probe and old motion checker. To compare the exact identities from that experiment use the same temporary executables.

```sh
python3 -B regional_marks.py "$FILTER" "$CLI13" "$FF13" "$CLI14" "$scratch/probe" "$scratch/old"
```

Regional recovery is file-only and buffers full pictures. The [graph examples](https://github.com/groovybits/ffmpeg-phalign/blob/1e2709ddef3c8821150b4c63f0053752ffa89020/BRIDGE.md) cover input limits, format conversion and audio sinks. With a build configured for libvmaf, this scores the accepted subset of a reference and its delivery. In the frozen Beacon joint-cut test, the graph below sent 63 pictures to VMAF, including nine additions. Scores on a selected subset can conceal missing or excluded pictures. Always retain the coverage report.

```sh
"$FF14" -nostdin -i reference.mkv -i delivery.mkv \
  -filter_complex '[0:v][1:v]framealign=regional_recovery=1:file_recovery=1[r][c];[c][r]libvmaf=n_threads=1:log_fmt=json:log_path=quality.json[q]' \
  -map '[q]' -f null -
```
