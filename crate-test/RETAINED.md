# Tracking a blend when both neighboring pictures survived

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

The [previous experiment](SKIPPED.md) isolated seven assisted recovery errors where the neighboring picture that contributed to the blend was also delivered. On the same two synthetic scenes the new rule withheld **six of the seven**. Every previously correct addition survived. No replacement picture was inserted. This reduces contamination in a downstream measurement without increasing the number of correct pictures found.

[Results and fixture hashes](retained-results.json) · [Rust implementation](https://github.com/groovybits/framealign/blob/ea9bc7a2554d136e731d3229bd2f2c1be6ded9a7/regional/retained.rs) · [FFmpeg examples](https://github.com/groovybits/ffmpeg-phalign/blob/b2420d86b7636fb8050144a577f8007601c9e415/BRIDGE.md)

[Next experiment reviewing initial matches](INITIAL.md)

## How it works

A moving color feature can leave a weak copy in one picture and a stronger copy at its expected position in the next. A simple comparison with the skipped picture misses this case.

1. Check the timing of seven delivered pictures against alternating two-step and one-step source intervals. Allow different clock origins and at most 2 ms of local timing error. Try either source and either direction.
2. Find the samples where a strong color feature arrives and leaves again. Test for a faint imprint in both color channels and at the corresponding moving luma samples. Require an attenuated feature in the delivered neighbor as well.
3. Track the center of the moving color samples over the seven pictures. Compare the residual with the local motion from the preceding to the following source picture. Require six positive projections overall and at least four positive projections per plane. Excessive jumps, a strong opposing projection or high luma error cancel the decision.
4. Withhold only an otherwise eligible regional addition. Report it in the existing phase veto count. The initial map stays locked. No authored labels enter the matcher.

This is a bounded, opt-in file experiment in the Rust CLI and the Rust-backed FFmpeg filters. The older native phalign filter, live processing and default options are unchanged.

## Results by mode

On 16 generated cadence comparisons, 1,040 delivered pictures had a unique eligible source. The table counts one direction once. The last column counts additions qualifying as modified pictures or ambiguous occurrences.

| CLI and filter | Correct pairs before and after | Accepted before → after | Incorrect additions before → after |
| --- | ---: | ---: | ---: |
| `--regional-audio` and `avalign=regional_recovery=1` | 566 | 797 → 791 | 22 → 16 |
| `--regional-recovery` and `framealign=regional_recovery=1` | 519 | 739 → 738 | 11 → 10 |
| `--regional-clock` and `framealign=regional_recovery=2` | 537 | 757 → 756 | 11 → 10 |

Picture and clock modes each accepted only one of the seven targets going in. Each dropped that one. In assisted mode, precision among recovery additions rose from 80/102 (78.43%) to 80/96 (83.33%). Precision over the entire assisted map rose from 566/797 (71.02%) to 566/791 (71.55%). Coverage stayed at 566/1,040 (54.42%). The 474 misses and 209 ineligible first-pass pairs remain. These deliberately difficult cases are development data.

The zero-based source and delivery indices removed in assisted mode were (49,23), (52,25), (55,27) and (58,29) on contact, and (52,25) and (55,27) on rollers. Contact (61,31) had only five positive motion projections. The other unresolved additions comprise five skipped-neighbor blends, six chroma-only mixtures, three local mixtures and one ambiguous repeat. In the two splice graphs, downstream libvmaf received 51 instead of 55 pictures and 46 instead of 48. Those counts show which pictures enter the score. The encoded video stays unchanged.

## Checks on other material

| Generated comparisons | Correct assisted pairs / eligible, unchanged | Assisted pairs accepted before → after |
| --- | ---: | ---: |
| 28 mixed-cadence development cases | 1,058 / 1,736 | 1,381 → 1,377 |
| 20 previous chip controls | 227 / 512 | 426 → 426 |
| 12 separate rate controls | 808 / 868 | 979 → 979 |
| 20 new confirmation cases | 602 / 816 | 1,019 → 1,019 |
| 24 earlier fixed comparisons | 1,661 / 1,888 | 1,690 → 1,690 |

The mixed cases influenced the noise checks. An earlier version flagged four clean positions there and one in a clean compression sweep when evaluated across the entire known correspondence. The final version flagged no clean position in those controls, including 1,278 opportunities across 18 H.264 encodes at odd CRFs from 23 through 39. We also restored each of the 21 modified assisted additions separately before encoding. All 21 clean counterparts survived. No evaluated mode lost a correct pair.

The 20 confirmation cases contain 816 clean and 664 modified positions. A separate diagnostic that evaluates every authored correspondence flagged 17 modified and zero clean positions. None were actionable regional additions. The actual assisted map retained 417 modified first-pass pairs. We cannot count those 17 flags as fixes or infer an improvement on unseen programs.

The confirmation inputs exposed a separate CLI issue. With an 83 ms start offset, the internal Y4M pipe could round two distinct timestamps onto one nominal frame tick. Both sides of this experiment use a microsecond encoder time base on that pipe. The CLI and filter checks verify the original timestamps. The correction does not generate frames.

## Reproduce

Use the [build prerequisites](REGIONAL-RC.md#repeat-the-comparison), Rust with Cargo, a general FFmpeg with libx264 and FFV1, ffprobe, Python 3.11 or newer with NumPy, and development files for libvmaf. The encoder build can affect the counts. Keep assertions enabled. The test scripts generate their own media.

| Build | FrameAlign checkout | FFmpeg adapter checkout |
| --- | --- | --- |
| BASE | [b233147, previous matcher with the pipe fix](https://github.com/groovybits/framealign/tree/b233147e83f9d74f009f22f118a1d56526970d64) | [158f584](https://github.com/groovybits/ffmpeg-phalign/tree/158f5840d971992ee0e98e0b5bbaaefda6430e6c) |
| NEXT | [ea9bc7a](https://github.com/groovybits/framealign/tree/ea9bc7a2554d136e731d3229bd2f2c1be6ded9a7) | [b2420d8](https://github.com/groovybits/ffmpeg-phalign/tree/b2420d86b7636fb8050144a577f8007601c9e415) |

For each row set CORE and BRIDGE to the respective absolute checkout paths. Build each row separately and keep the resulting framealign and ffmpeg executables in the indicated BASE or NEXT directory. The bridge script prints the FFmpeg executable path.

```sh
cargo build --release --locked --manifest-path "$CORE/Cargo.toml"
sh "$BRIDGE/build-bridge.sh" "$CORE" --enable-libvmaf
```

Leave CORE and BRIDGE pointing at NEXT. Set CLI13 to the Beta 2 CLI. Run from this crate-test directory on the research/regional-checks branch.

```sh
set -eu
export FRAMEALIGN_FFMPEG="$NEXT/ffmpeg"
for group in cadence mixed blind chips confirm
do
  python3 -B retained_verify.py "$CORE" "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" \
    "$NEXT/framealign" "$NEXT/ffmpeg" --group "$group" > "$group.json"
done
python3 -B retained_sweep.py "$CORE" "$BRIDGE"
python3 -B retained_vmaf.py "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" \
  "$NEXT/framealign" "$NEXT/ffmpeg"
python3 -B regional_verify.py "$BRIDGE" "$CLI13" "$NEXT/framealign" "$NEXT/ffmpeg" \
  --previous-regional "$BASE/framealign" --group frozen
```

[The differential test](retained_verify.py) checks that the candidate only removes previous additions, preserves distances and locked pairs, and agrees with the standalone veto on the removed coordinates. The five groups include 96 comparisons plus 21 single-picture restorations. Three modes and both input orders give 702 candidate graph checks. The checks compare indices, timestamps, steps, gap reports and decoded outputs with the Rust results. The [compression sweep](retained_sweep.py), [VMAF row check](retained_vmaf.py) and fixed comparisons are additional. The earlier [cadence comparison](CADENCE-RC.md) remains a record of the previous additive-only experiment.
