# Tracking several moving regions through changes in frame rate

Christi Kennedy · Ensomnia Labs · December 21, 2026 · Research toward RC1

A small amount of the preceding or following exposure can survive inside an otherwise well-timed picture. The [previous review](INITIAL.md) followed one compact moving region. Here we test whether multiple regions point toward the same neighboring exposure, including a picture omitted from a lower-rate delivery.

**The new review removed 103 of the 644 remaining modified first-pass matches on the 24 development comparisons. All 1,309 correct first-pass matches survived.** The audio-assisted map kept 1,321 of 1,350 eligible matches after recovery. Its precision rose from 1,321/1,965 (67.23%) to 1,321/1,862 (70.95%). The other 541 accepted pictures contain authored changes. Precision measures correct unique pairs among all accepted pairs. Coverage measures correct pairs among all eligible pairs.

These 24 comparisons were previously held out. They informed this design and now count as development data. The source pixels and the edit recipe establish the intended pair before compression. A tiny change can disappear during encoding. An exclusion means that the detector is uncertain. It does not establish how a picture was made.

## Which cases changed

The [diagnostic](multi_limits.py) replays the earlier decision on the original first-pass coordinates, then intersects it with the actual map difference. Each row describes the first check that failed in that version. These counts are disjoint.

| Earlier limitation | Before | Additional exclusions | Left |
| --- | ---: | ---: | ---: |
| No usable compact region | 312 | 67 (21.47%) | 245 |
| Local clock or edge | 237 | 35 (14.77%) | 202 |
| Weak center evidence | 94 | 1 | 93 |
| Sequence or neighboring matches | 1 | 0 | 1 |
| Total | 644 | 103 (15.99%) | 541 |

All 35 timing gains were interior pictures. The donor exposure survived in the delivery for 20 and was skipped for 15. The 103 exclusions included two 4% mixtures, 57 at 7% and 44 luma-only at 12%. No additional 17% color-only mixtures were caught. The old check still excludes its original four, giving 107 exclusions across the original 648 modified first-pass pairs. Strength, scene, plane, cadence and encoder settings vary together, so these are counts for the recipes tested.

### How the review works

* In each direction, center a seven-picture window on a locked match. Subtract the two timestamps at the lock to remove the difference in start times. For each delivered timestamp look for a source picture within 2 ms. Require a steady local source clock, one to three source ticks per delivered step, consistent locks on either side and no contradictory lock.
* Compare each delivered picture with its source picture and both adjacent source pictures on the fast clock. Work on the 4:2:0 lattice in a 4×4 grid. Project the discrepancy onto the temporal change, and compare the projections against both one-sided neighbors. Keep brightness and each color channel separate.
* Link independently moving centroids by reciprocal nearest neighbors. Three or more distinct tracks must support a common direction, with adequate spatial separation, bounded noise and at least five votes per track including evidence before and after the center. A weak center cannot borrow a verdict from an uninterrupted run of neighbors.
* Require the same channel test, direction and source deck to agree on a majority of the seven centers, including supporting locks before and after the suspect picture. Only independently matched centers vote. A run of three plausible flags can still result from compression. Short, genuine blends can be missed.
* Merge the exclusions with the previous check after the search. The review never replaces a withheld match. The CLI reports zero-based indices in `regional.initial_withheld`, distances and `regional_motion` in `possible_mixtures`, and `possible_mix` on both sides. Use `--regional-recovery`, `--regional-audio` or `--regional-clock` on bounded completed files. The corresponding FFmpeg graphs use the same Rust implementation. The default and native `phalign` paths are unchanged.

## How far the result travels

Scores count the forward audio-assisted comparison once. We also checked the reversed inputs, picture-only mode and shared-clock mode. Each mode removed the same first-pass coordinates, even though their recovered pairs differ. The [machine-readable results](multi-results.json) include each changed coordinate.

| Generated family | Comparisons | Correct before and after / eligible | Accepted before → after |
| --- | ---: | ---: | ---: |
| Earlier cadence | 16 | 566 / 1,040 | 753 → 753 |
| Earlier mixed cadence | 28 | 1,058 / 1,736 | 1,357 → 1,357 |
| Small regions | 20 | 227 / 512 | 426 → 426 |
| Earlier blind | 12 | 808 / 868 | 979 → 979 |
| Earlier confirmation | 20 | 602 / 816 | 1,019 → 1,019 |
| Development target | 24 | 1,321 / 1,350 | 1,965 → 1,862 |
| Clean stress controls | 18 | 1,091 / 1,428 | 1,091 → 1,091 |
| New comparison set | 32 | 1,548 / 1,632 | 2,481 → 2,464 |

The [new comparison set](multi_blind.py) has four scene families, independent clocks, an irregular cadence and a rate transition. We froze the first candidate before scoring it, then tightened the check after separate clean regressions. Treat the final score as a replay. All 17 new exclusions came from one full-rate compass delivery. **916 of the previous 933 accepted blends survived.** No additional timing gains appeared here. The clean score graphics, pans and strobes [in the stress set](multi_clean.py) were used to reject earlier versions. The separate fixed 24 comparisons retained 1,661/1,888 correct assisted pairs, 17 modified pictures and 12 ambiguous occurrences. They are a different set from the 24 development comparisons.

### Why the first candidate was rejected

The [first candidate](https://github.com/groovybits/framealign/tree/a77210520a3f6bd250872fc99d82cb6aa789b011) with the [paired adapter](https://github.com/groovybits/ffmpeg-phalign/tree/5f26136b882b78bf286d84f43f3b16cf94412762) excluded 132 modified matches on the 24 development comparisons and 40 on the new set. The [generated results](multi-exploratory.json) record the earlier version for comparison. Separate transcode checks revealed clean losses, including a restored picture that was still rejected after re-encoding. We rejected that candidate. The final rule trades 29 exclusions on the development set for protection against short runs of compression errors. The lost exclusions include examples of genuine color changes.

### Checks for false exclusions

Some early designs passed every original clean control but still rejected a single clean picture restored inside a sequence of blends. The strongest failure was at heavy compression. The final rule caps motion-weighted error, requires independent paths and rejects noisy or excessively widespread activity.

We restored each of the 644 positions separately before H.264 encoding. The [standalone test driver](multi_all.rs) exercised both directions of the authored path, including matches that would normally be absent. It made no new flags on clean pictures. For each of the 103 exclusions we also checked the actual matcher and filter after restoration. The baseline accepted 103 restored targets and the new build kept 103. All 2,840 correct pairs across those runs survived. All 17 restorations in the newer comparisons kept their target, with 391 previously correct decisions across the reruns. Repeated observations of the same pictures are correlated. A further 182 clean H.264 encodes yielded zero new flags over 19,656 positions.

The [graph comparison](multi_verify.py) checks both directions, distances, steps, timestamps, gaps, pixel values and available PCM. It rejects new pairs, lost correct pairs, changes to additions, and changes to the earlier exclusions. There were 1,020 candidate graph checks across 170 comparisons and 120 forward assisted restoration checks. On the four affected development deliveries, [VMAF](multi_vmaf.py) received 236 pairs instead of 339, exactly the new assisted count. Fewer scores do not imply higher image quality.

A clean transcode can still trigger the earlier detector. Monitor exclusions as well as accepted pairs. Unrelated low-motion material and cuts need separate checks. The next priority is to distinguish a repeatable compression error from a weak second exposure, especially in chroma. [Local rendition recipes](RENDITIONS.md) test different codecs, GOP structures, edits and rates with media supplied by the tester.

## Reproduce the comparison

See the [prerequisites and Beta 2 instructions](REGIONAL-RC.md#repeat-the-comparison). Use Rust, Cargo, Python 3.11 or newer, NumPy, FFmpeg with libx264 and FFV1, ffprobe and libvmaf development files. Use the same codec builds on both sides. Encoder differences can change the exact counts. Keep Python assertions enabled. The restoration driver defaults to one process. Pass `--jobs 5` to multi_controls.py to divide the restoration cases among five workers when resources allow.

| Build | Rust | FFmpeg adapter |
| --- | --- | --- |
| BASE | [4395436](https://github.com/groovybits/framealign/tree/43954363be0936f36767cc2115b3414027d4edc0) | [4a8a01c](https://github.com/groovybits/ffmpeg-phalign/tree/4a8a01c63168d844e787447212d47d2286b4de5f) |
| NEXT | [bf1836d](https://github.com/groovybits/framealign/tree/bf1836d051a37999611fb9af6cfc54f02fc61812) | [fbbb9db](https://github.com/groovybits/ffmpeg-phalign/tree/fbbb9db444dd13072fe54c00e3837e1397060b9f) |

Set CORE and BRIDGE to the absolute checkout paths for each row. Build each row separately and save its executables as framealign and ffmpeg in separate BASE and NEXT directories.

```sh
cargo build --release --locked --manifest-path "$CORE/Cargo.toml"
sh "$BRIDGE/build-bridge.sh" "$CORE" --enable-libvmaf
```

Run in the crate-test directory on research/regional-checks, with CORE and BRIDGE pointing to NEXT sources. CLI13 is the Beta 2 CLI. The fixed comparison also uses the [earlier Rust CLI](https://github.com/groovybits/framealign/tree/ea9bc7a2554d136e731d3229bd2f2c1be6ded9a7) at PREV11.

```sh
set -eu
out=$(mktemp -d)
export FRAMEALIGN_FFMPEG="$NEXT/ffmpeg"
set -- "$CORE" "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" "$NEXT/framealign" "$NEXT/ffmpeg"
for group in cadence mixed chips blind confirm fresh pressure novel
do
  python3 -B multi_verify.py "$@" --group "$group" > "$out/$group.json"
done
for group in clean fresh novel
do
  python3 -B multi_controls.py "$@" --group "$group" > "$out/control-$group.json"
done
python3 -B multi_limits.py "$CORE" "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" \
  "$out/fresh.json" > "$out/limits.json"
python3 -B multi_vmaf.py "$BRIDGE" "$BASE/framealign" "$BASE/ffmpeg" \
  "$NEXT/framealign" "$NEXT/ffmpeg" "$out/fresh.json" > "$out/quality.json"
python3 -B regional_verify.py "$BRIDGE" "$CLI13" "$NEXT/framealign" "$NEXT/ffmpeg" \
  --previous-regional "$PREV11" --group frozen > "$out/frozen.log"
python3 -B multi_score.py "$out" > "$out/results.json"
diff -u multi-results.json "$out/results.json"
```

To reproduce the earlier experimental file, use the first candidate and paired adapter above for NEXT. Include mixed in the restoration loop, call multi_score.py with --exploratory and compare with multi-exploratory.json. The supplied-media tests are separate. No footage or private source list is required for the generated checks.
