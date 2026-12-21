# When the first match is a partial exposure

Christi Kennedy · Ensomnia Labs · December 21, 2026 · Research toward RC1

The previous matcher screened [newly recovered pairs](RETAINED.md). The initial match could still pass a slightly blended picture. We tested a separate review of those earlier decisions in the Rust CLI, FFmpeg framealign and FFmpeg avalign.

**On 16 development comparisons we removed 38 of 209 ineligible initial pairs and retained all 486 correct initial pairs. On 24 new comparisons we removed four of 648 and retained all 1,309 correct initial pairs.** The four came from a single delivery. The result is specific to a narrow type of motion. All counts below score each comparison once.

[Measurements and coordinates](initial-results.json) · [Rust implementation](https://github.com/groovybits/framealign/blob/43954363be0936f36767cc2115b3414027d4edc0/regional/initial.rs) · [FFmpeg build and usage](https://github.com/groovybits/ffmpeg-phalign/blob/4a8a01c63168d844e787447212d47d2286b4de5f/BRIDGE.md)

## What the review does

The search uses the entire original map. After recovery, the matcher can withhold an initial pair without searching for a replacement. This preserves the evidence used by the previous recovery step. The review only runs in the optional bounded file modes.

1. Check for a locally steady cadence on both decks, with at most 2 ms spread in frame intervals. Require neighboring locks consistent with the same offset. The two streams may have different start times.
2. Follow a compact moving region identified by changes in the two chroma planes. For each affected sample, measure the difference between the decks in the direction of each neighboring exposure. Pool the samples over 2×2, 6×6 and 10×10 luma footprints, including their corresponding chroma. Measure the current frame in both source orders.
3. A strong color imprint needs evidence in at least five of seven pictures. A faint imprint needs luma and color evidence, plus at least eight supporting pictures out of thirteen. Both checks need motion support before and after the center. Large jumps, excess noise and poor temporal agreement can prevent a decision.
4. Omit the suspect pair from both outputs. The CLI exposes its coordinates in `regional.initial_withheld`, its original distance in `possible_mixtures` with reason `regional_motion`, and a `possible_mix` gap on both sides. The graph reports the `initial_withheld` count. No regional additions changed in the tests.

## What changed on the original 16 comparisons

A correct match needs the unique, unmodified authored source identity before compression. Consecutive or repeated occurrences with no unique correspondence count as ambiguous. A blend at exactly the right time still fails this test. The 209 comprised 201 modified pictures and eight ambiguous occurrences. None had a wrong time index under this labeling scheme.

| Initial acceptance problem | Before | Withheld | Still accepted |
| --- | ---: | ---: | ---: |
| Local 5% mixtures | 167 | 22 | 145 |
| Chroma-only mixtures near a hold | 18 | 16 | 2 |
| Luma-only mixtures around cuts | 13 | 0 | 13 |
| Splice mixtures | 3 | 0 | 3 |
| Ambiguous repeats | 8 | 0 | 8 |
| **Total** | **209** | **38** | **171** |

Initial precision rose from 486/695 (69.93%) to 486/657 (73.97%). After recovery the picture, audio-assisted and shared-clock modes had different starting maps. All three removed the same 38 original pairs.

| Mode | Accepted before → after | Correct before and after | Final precision before → after |
| --- | ---: | ---: | ---: |
| Rust picture / FFmpeg framealign | 738 → 700 | 519 | 70.33% → 74.14% |
| Rust assisted / FFmpeg avalign | 791 → 753 | 566 | 71.55% → 75.17% |
| Rust common clock / FFmpeg framealign | 756 → 718 | 537 | 71.03% → 74.79% |

Assisted recovery still adds 80 correct pairs, 15 modified pictures and one ambiguous repeat. With 171 errors left from the first pass, that leaves 187 ineligible acceptances on the assisted map. Coverage remains 566/1,040 (54.42%). The review rejected false accepts without adding more correct matches. The fixed 24-comparison set remains at 1,661/1,888 (87.98%) assisted coverage.

On the affected assisted graphs, downstream VMAF received 86 instead of 94 pairs on contact hold, 93 instead of 103 on contact local, 73 instead of 81 on rollers hold, and 94 instead of 106 on rollers local. The graph passes the surviving pictures to the metric. This changes the population being scored.

## How far the result travels

| Generated group | Correct assisted / eligible before and after | Modified initial pairs removed |
| --- | ---: | ---: |
| 28 mixed-cadence development comparisons | 1,058 / 1,736 | 20 |
| 20 chip controls | 227 / 512 | 0 |
| 12 rate controls | 808 / 868 | 0 |
| 20 prior confirmation cases | 602 / 816 | 0 |
| 24 new comparisons | 1,321 / 1,350 | 4 |

The [new generator](initial_blind.py) provides 12 paired clean and altered deliveries on three scene families. Of 666 intentionally modified positions, 648 were accepted on the initial pass. All four exclusions were chroma-only on one moving-orbits delivery. Zero of the 178 accepted 4% blends, 157 accepted 7% blends and 158 accepted luma-only blends were removed. The remaining 151 chroma-only blends also survived. All 1,321 correct assisted matches were retained. These figures measure synthetic stress cases. A high coverage figure can coexist with many ineligible acceptances.

The [diagnostic](initial_limits.py) measures the first unmet requirement on actual modified initial pairs. On the 16 development comparisons, 124 lacked strong enough center evidence, 16 had no usable motion region, 15 lacked sequence or lock support and eight had a clock or edge limitation. On the new comparisons, 312 had no usable region, 237 failed the local timing or boundary check, 94 failed the center evidence check and one failed the sequence or lock check. These counts describe the detector's limits on generated clips. They cannot estimate error frequency in broadcast video.

Next, test independently tracked moving regions and use actual presentation times to follow changes of cadence. Keep the single-picture controls when testing a weaker center signal.

## Guarding the clean pictures

The two development scenes influenced threshold selection. An early version flagged clean frames under strong compression. A later version protected each restored target but incorrectly dropped source 77 / delivery 81 after restoring delivery 59 on contact hold. The fix bounds local noise on the supporting votes themselves. A noisy neighbor can no longer contribute to the weak-mixture vote merely because the center appears clean.

The final clean sweep covered 182 H.264 encodes, five presets and two GOP lengths. No flag appeared across 19,656 authored positions, including positions at which the matcher normally abstains. These are repeated encodings of two scenes. In 201 separate single-picture restorations, 200 restored targets were accepted by the baseline and all 200 survived. One already lacked a match in the baseline. No restored target was flagged. All 5,139 correct decisions across the 201 runs survived, including repeated observations of the same content. The earlier 21 clean recovery targets also survived. Some changes propagate to nearby coded pictures, which is why the test compares the entire map.

## Reproduce the comparison

Use the [prerequisites and Beta 2 binary instructions](REGIONAL-RC.md#repeat-the-comparison), with Rust, Cargo, Python 3.11 or newer, NumPy, a general FFmpeg with libx264 and FFV1, ffprobe and libvmaf development files. Codec versions may affect the counts. Keep Python assertions enabled. All video and audio fixtures are generated locally.

| Build | FrameAlign source | FFmpeg adapter |
| --- | --- | --- |
| BASE | [ea9bc7a](https://github.com/groovybits/framealign/tree/ea9bc7a2554d136e731d3229bd2f2c1be6ded9a7) | [b2420d8](https://github.com/groovybits/ffmpeg-phalign/tree/b2420d86b7636fb8050144a577f8007601c9e415) |
| NEXT | [4395436](https://github.com/groovybits/framealign/tree/43954363be0936f36767cc2115b3414027d4edc0) | [4a8a01c](https://github.com/groovybits/ffmpeg-phalign/tree/4a8a01c63168d844e787447212d47d2286b4de5f) |

For each row set CORE and BRIDGE to the corresponding absolute checkout paths. Build with the following commands. Save the CLI and FFmpeg printed by the bridge build as framealign and ffmpeg in separate BASE and NEXT directories.

```sh
cargo build --release --locked --manifest-path "$CORE/Cargo.toml"
sh "$BRIDGE/build-bridge.sh" "$CORE" --enable-libvmaf
```

Leave CORE and BRIDGE set to the NEXT sources. CLI13 is the Beta 2 CLI. Run the following from the crate-test directory of the research/regional-checks branch.

```sh
set -eu
out=$(mktemp -d)
export FRAMEALIGN_FFMPEG="$NEXT/ffmpeg"
set -- "$CORE" "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" "$NEXT/framealign" "$NEXT/ffmpeg"
for group in cadence mixed chips blind confirm fresh
do
  python3 -B initial_verify.py "$@" --group "$group" > "$out/$group.json"
done
for group in clean restores recovery
do
  python3 -B initial_controls.py "$@" --group "$group" > "$out/$group.json"
done
python3 -B initial_limits.py "$CORE" "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" > "$out/limits.json"
python3 -B retained_vmaf.py "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" \
  "$NEXT/framealign" "$NEXT/ffmpeg" --initial > "$out/quality.json"
python3 -B regional_verify.py "$BRIDGE" "$CLI13" "$NEXT/framealign" "$NEXT/ffmpeg" \
  --previous-regional "$BASE/framealign" --group frozen > "$out/frozen.log"
python3 -B initial_score.py "$out" > "$out/results.json"
diff -u initial-results.json "$out/results.json"
```

[The differential check](initial_verify.py) compares positions, distances, gap reasons, steps, timestamps, output pixels and available PCM in both directions. Six groups cover 120 comparisons in three modes and two input orders, for 720 candidate graph checks. The [single-picture controls](initial_controls.py) add 222 forward assisted checks for a total of 942. VMAF, the fixed comparisons and the clean sweep are additional. Earlier scripts that require every old pair to survive are pinned to their historical experiments.
