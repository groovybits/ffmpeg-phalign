# Check the two Rust packages on a known video edit

Christi Kennedy · [Ensomnia Labs](https://ensomnia.net/lab/)

The five-second [generator](https://github.com/groovybits/framealign/blob/48cda30e3268074264cd409f2d78fef244dfbad4/motion.py) drops picture 27 and inserts black at output position 77. Both files still have 120 pictures. The expected map has 119 distinct pairs. All positions start at zero.

On this edit, the packaged FrameAlign CLI and library recovered all 119 pairs in both input orders. The Rust-backed FFmpeg filter and native PHAlign each emitted the expected 119 pairs with both original timestamps on every run. All 12 graphs ran successfully across two filters, three metrics and two input orders. The Rust paths also agreed on every hash distance. Native PHAlign uses its own hash.

This checks one edit and the connections between programs. It does not measure general accuracy or require equal quality scores between metrics.

[Frozen A/V comparison and file recovery](BETA-AV.md) · [File policy follow-up](check_file_holdout.py)

Alpha 3 research covers [matching repeated footage](REPEATS.md), [distinguishing weak blends from compression](BLENDS.md) and [when to retry a file after a gap](GAP-POLICY.md).

## Run the comparison

Start in the root of the main branch of ffmpeg-phalign. Use two new directories for the source checkouts. Install Python 3.10 or newer, Rust, Cargo and a full FFmpeg with ffprobe, FFV1, libx264 and testsrc2. The [separate FFmpeg build](https://github.com/groovybits/ffmpeg-phalign/blob/3de899fb6b960688b51d9accde22baef430d0517/BRIDGE.md#reproduce-the-build) also needs a C compiler, Make, pkg-config and libvmaf.

```sh
git clone -b research/ffmpeg-bridge https://github.com/groovybits/framealign.git ../test-core
git -C ../test-core switch --detach 48cda30e3268074264cd409f2d78fef244dfbad4
git clone -b research/rust-bridge https://github.com/groovybits/ffmpeg-phalign.git ../test-filter
git -C ../test-filter switch --detach 3de899fb6b960688b51d9accde22baef430d0517
sh ../test-filter/build-bridge.sh ../test-core --enable-libvmaf --enable-filter=libvmaf
```

Set `FF` to the executable printed by the build script. Then run

```sh
python3 crate-test/check.py ../test-core ../test-filter "$FF"
```

[check.py](check.py) packages both checkouts offline, installs the CLI into a temporary directory, generates the inputs and checks the map against the known edit. It decodes gray, Cb and Cr planes and converts actual presentation timestamps to microseconds. [main.rs](main.rs) builds against the extracted packages, compares the library with the CLI and checks the indices and original clock ticks parsed from FFmpeg. Each filter feeds SSIM, PSNR and VMAF separately. Failed checks exit with an error. The test leaves the system FFmpeg unchanged.

## Audio and full-reference picture metrics

The published pair is [framealign 0.3.0-alpha.9-bridge.12](https://crates.io/crates/framealign/0.3.0-alpha.9-bridge.12) with [ffmpeg-phalign 0.1.0-alpha.5](https://crates.io/crates/ffmpeg-phalign/0.1.0-alpha.5). Follow the [audio test instructions](https://github.com/groovybits/ffmpeg-phalign/blob/3de899fb6b960688b51d9accde22baef430d0517/AUDIO.md#reproducing-the-generated-evidence) to test the first audio stream and relative timing.

The standalone CLI calculates the map. With a libvmaf build that supports the requested features, the FFmpeg graph below collects VMAF, PSNR by plane, floating-point SSIM and full-reference CAMBI over those aligned pictures. Put the candidate first at the metric inputs. Keep the original clocks in the alignment log.

```sh
"$FF" -hide_banner -nostats -i reference.mkv -i edited.mp4 \
  -filter_complex '[0:v:0][1:v:0]framealign=relock=1:texture=1:blend_guard=1:context=1:guard_chroma=1:guard_replays=1[vr][vc];[vc][vr]libvmaf=feature=name=psnr|name=float_ssim|name=cambi\\:full_ref=true:log_fmt=json:log_path=quality.json[q]' \
  -map '[q]' -f null - 2>alignment.log
```

In the five-second example, every one of the 119 paired frames had all four metric families. VMAF model selection, pixel conversion and pooling affect values. A quality score applies only to the pictures that reached the metric.

## Can common sound locate a missed picture?

[Run the acoustic search experiment](sound_hints.py) from this directory's parent using the pinned research checkout above. Use NumPy, the published CLI and the patched FFmpeg. The test generates all media in a temporary directory.

```sh
python3 -B crate-test/sound_hints.py ../test-filter "$CLI" "$FF"
```

One generated 90-picture sequence contains a slowly moving 3 × 3 patch and six identical pictures. Nine lossless variants cover no edits, a common cut, a picture-only cut, a sound-only cut, a 100 ms audio shift, silence, a loop, replacement sound and a picture hold. The generated sound is seeded noise. Results count the two input orders once. The same scene recurs across variants. Each output triple gives uniquely correct, wrong-time and ambiguous or modified positions.

| Result on nine variants | Correct | Wrong time | Ambiguous |
|---|---:|---:|---:|
| Rust map | 546 | 0 | 0 |
| Native PHAlign map | 315 | 0 | 0 |
| Video timing hints | 104 | 0 | 9 |
| Acoustic timing hints | 58 | 49 | 13 |

There were 737 eligible picture pairs. The Rust map missed 191. Acoustic hints require anchors on both sides within 90 ms and timing residuals within 6 ms. For a diagnostic only, we checked whether each proposed pair was unique and byte identical in decoded YUV and compatible with the existing order. This retained 104 video hints and 124 from the union of video and acoustic hints. All 20 additional candidates agreed with the source map. There were 67 misses left in that hypothetical union. No accepted picture was withdrawn or added to the actual filter.

A full-picture lookup alone found all 191 missed pairs. Audio helped the restricted search over timing proposals, but there is no demonstrated benefit over an exhaustive lossless lookup. A tenth case added a moving mark to every delivered picture. Neither filter withheld all changed frames. Both returned 35 time correspondences. The independent byte check admitted zero new pairs there. The next test needs compression, where byte equality will no longer suffice.

## Compressed picture recovery with one proposal per position

Christi Kennedy · Ensomnia Labs · December 21, 2026

Use the pinned checkout and commands above with NumPy. Each [generated trial](compressed_hints.py) prints one JSON row. Run the two groups separately.

```sh
python3 -B crate-test/compressed_hints.py ../test-filter "$CLI" "$FF"
python3 -B crate-test/compressed_hints.py ../test-filter "$CLI" "$FF" --confirmation
```

The first group moves small markers across two textured backgrounds. The second uses a new diagonal path and adds sound edits 12 pictures before or after the video edit. Each group includes holds, a six-picture pause, shifts, replaced audio, a loop, silence and cuts to either or both streams. Reference H.264 CRF 20, deliveries CRF 28/39 then 31/37, 30 fps and seeded PCM noise. The same pictures recur across cases. Counts exclude the moving ticker controls and count the two input orders once.

Each strategy proposes one partner per free position per direction within 64 positions, respecting the existing map. The trial checks the same number of candidate slots per strategy, 3,786 then 2,034. Audio extraction is extra work. The video proposal uses gap hints then a nearby locked offset. The audio variant substitutes a unique bracketed timing hint. The confirmation group also tests a stricter variant that requires a change of offset and sound support at both adjacent video locks.

Subtract the median of up to five luma pictures. On each side find the most active tile and compare motion across its 3 × 3 neighborhood. Require sufficient energy, correlation of at least 0.80 on both patches, a 0.12 lead over the four nearest temporal alternatives on each stream, a full-picture tile error ceiling, reciprocal selection and consistent order. This diagnostic caches the short clips. Each motion descriptor needs only two future pictures.

| Method | First group, 3,076 eligible | Confirmation, 1,866 eligible |
|---|---:|---:|
| Native PHAlign | 1,116 | 682 |
| Shipped Rust map | 1,491 | 1,043 |
| Rust plus verified video proposals | 2,144 | 1,414 |
| Rust plus verified audio substitutions | 1,944 | 1,361 |
| Rust plus verified substitutions supported at both ends | Untested | 1,429 |

The script prints each proposal set separately from the shipped map. Triples count correct, wrong-time and ambiguous or modified pictures. No wrong or ambiguous pairs survived these checks on the ordinary controls. The 134 wrong-time proposals in the stricter confirmation group before visual screening show why timing alone is unsafe. No original Rust pairs were withdrawn. Rust CLI and FFmpeg agreed on original indices, distances, timestamps and edit steps. The test also checks decoded YUV bytes and unscored hints in both directions.

Relative to video proposals alone, unrestricted sound gained 38 and displaced 238 correct candidates in the first group. Requiring support at both ends gained 17 and displaced two on confirmation. It left 437 misses. With a joint cut, the wait for a correct pair fell from 11 delivery positions to zero and one at the two compression levels. With a late sound cut the wait rose from 11 to 12 and 13. Both losses were there.

With a moving ticker every frame was modified. Existing Rust and native paths respectively reported 125 and 124 time correspondences in the first group and 66 and 62 in confirmation. No extra verified proposals passed on these controls. These are related synthetic tests. No production matcher or scoring settings changed. Test preserving the visual proposal during disagreements before considering the shared core.

## Protecting visual matches when sound edits arrive late

Use the same pinned programs, full FFmpeg, Python and NumPy as the compressed comparison. In [the two-candidate test](dual_hints.py), the first command repeats the previous 24 diagonal cases with both new strategies. The second runs 22 generated challenges on a curved motion path. All inputs are temporary.

```sh
python3 -B crate-test/dual_hints.py ../test-filter "$CLI" "$FF"
python3 -B crate-test/dual_hints.py ../test-filter "$CLI" "$FF" --fresh
```

Each direction keeps the first video choice. Where a distinct alternative fits, the video strategy tries the offset at the opposite locked picture or an unused adjacent position. The audio strategy gives that slot to a unique different acoustic hint when available. Both apply the same visual checks. Only reciprocal candidates that preserve the existing order and every verified first choice can be added. These are experimental proposals. The shipped CLI and FFmpeg scoring paths are unchanged.

**Prior diagonal cases.** The earlier two losses were one position (A49/B41, zero-based) at CRF 31 and 37 when sound changed 12 pictures late. Both two-candidate strategies retained that position at both compression levels. The wait for a uniquely correct picture after the edit fell from 12 and 13 delivery positions under the previous substitution rule to zero and one. Across 22 ordinary comparisons, each strategy had 2,034 first and 2,020 second slots across both directions. Sound redirected 200 second slots and gained no correct pairs over the visual alternative. Both added 469 unique pairs with zero errors or first-choice losses. Neither added a pair on two additional moving ticker tests.

| Measurement | Earlier diagonal cases | Fresh curved motion cases |
|---|---:|---:|
| Eligible unique pairs | 1,866 | 1,434 |
| Native PHAlign correct | 682 | 522 |
| Shipped Rust correct | 1,043 | 798 |
| Rust plus one visual proposal | 1,414 | 1,048 |
| Rust plus previous corroborated substitution | 1,429 | 1,063 |
| Rust plus either two-candidate strategy | 1,512 | 1,073 |
| Missed unique pairs with two candidates | 354 | 361 |

**New challenges.** H.264 CRF 29 and 38 cover unmodified pictures, single and double cuts, late sound, 5% and 25% blends, a dissolve, exact loops in one or both streams, and small moving marks in luma or chroma. Each strategy had 2,204 first and 2,198 second slots. No acoustic proposal differed from the visual fallback in this group. The comparison therefore cannot establish a general benefit from audio. Candidate budgets exclude audio extraction cost.

The two slots proposed 414 pairs beyond the shipped map. Of those, 275 were uniquely correct, 77 modified and 62 ambiguous. The source picture IDs agreed even on the replays. The 77 modified proposals include 40 chroma marks, three luma marks, 14 weak blends, ten quarter blends and ten dissolves. The [occurrence audit](REPEATS.md) found that ten of the 62 pointed to the inserted copy. The original source-index test could not distinguish those copies. The original Rust and native maps also contained 169 and 116 modified correspondences respectively. Exclude these from exact-picture recall. No primary choices were lost, but 139/414 additions (33.57%) cannot be counted as exact. The second slot alone added 25 unique pairs and 16 modified pictures beyond the first slot. Those 16 of 41 additions (39.02%) keep the experiment outside quality scoring.

Each JSON row gives separate counts for the installed paths and additional proposals. Each six-value array gives uniquely correct, wrong-time unmodified, modified, ambiguous, wrong copies within ambiguity, and shifted positions within modifications. Only the first four counts are disjoint. The slots array gives primary, additional and audio-redirected counts across both directions. Position counts include both compression levels and recurring footage across variants. Each input order counts once for parity and the pair totals count only one direction. The CLI and Rust-backed filter agreed on original indices, timestamps, distances, steps and decoded picture bytes in both directions. Native maps agreed across directions here.

See the [repeat and second-take tests](REPEATS.md) and the [moving color checks](#testing-both-chroma-planes-during-a-pan). Require unchanged correct pairs and no extra modified, ambiguous or wrong-time matches before considering the shared core.

## What can we see at a possible commercial break?

A shared program gives us a useful question. Where do the feeds diverge, and where do they rejoin? The [scene report](https://github.com/groovybits/framealign/blob/48cda30e3268074264cd409f2d78fef244dfbad4/SCENES.md) uses hard cuts, color and ordered visual fingerprints. It can locate differences without knowing why the pictures changed. A single recording also supports a search for recurring shots and blocks.

[Run the section test](break_sections.py) with the pinned checkout, NumPy and programs described above.

```sh
python3 -B crate-test/break_sections.py ../test-filter "$CLI" "$FF"
```

The test encodes synthetic shots at 30 fps with H.264 CRF 22 and 24. X and Y last 18 frames each. The table counts each case once. The CLI and Rust-backed FFmpeg filter agreed on shot boundaries, links, recurrence flags, pair indices and hash distances in both input orders. The CLI also reports extra intervals. Frame numbers start at zero.

| Reference and delivery | Scene evidence at frames 36 through 53 | Correct shared pairs |
|---|---|---:|
| ABC and AXBC | X is an extra range in delivery | 104/104 |
| AXBC and AYBC | X and Y have no peer. Neither side has an extra range | 104/104 |
| AXBC and AXBC | X matches across feeds. There is no gap | 122/122 |

Looking for an extra range alone would miss a same-length regional replacement. Comparing two feeds alone cannot tell whether a shared shot is a commercial. These inputs contain no labeled ads. The numbers measure alignment only.

**Research roadmap.** Mark possible breaks for review with start and return times, which feeds changed and the evidence for each interval. Check recurring video and sound against known spots separately. Keep promos, replays, station IDs, repeated openings and delivery failures as controls. Measure missed breaks, false alarms per program hour and boundary timing error on independently labeled broadcasts. Keep these annotations separate from frame acceptance and quality scores.

## Can nearby color changes identify a small overlay?

[Run the diagnostic](chroma_hints.py) with the pinned programs above, NumPy, FFmpeg and libx264. Use a new results folder. It compares three ways to flag modified pictures in the two-candidate sound experiment. None changes the matcher or adds pairs to quality scoring.

```sh
mkdir chroma-results
for group in controls curved holdout; do
    python3 -B crate-test/chroma_hints.py ../test-filter "$CLI" "$FF" "$group" > "chroma-results/$group.jsonl" || exit 1
done
```

A color edge displaced by compression can give a large pixel difference even when the original pictures match. For each decoded 8-bit 4:2:0 pair, test every 3 × 3 patch in Cb and Cr independently. The detector sees neither the stamp location nor the edit map.

* **Direct** flags a difference of at least 24 code values between corresponding patch means.
* **Local** flags a patch mean at least 18 codes outside the minimum to maximum range of the other picture's surrounding 7 × 7 samples. Check both directions.
* **Track** looks for a weaker excursion of 8 codes now, plus excursions of at least 14 in three pairs, one reaching 18. Require the same plane and direction within six chroma samples horizontally and vertically, within three pictures on both clocks. The current picture can vote. The test uses up to seven residual maps. It runs on an existing correspondence map, so this memory bound applies only to the color check.

**Earlier cases.** All three tests retained the two recovered positions in the late sound edit. Local and Track kept all 469 correct additions in the 24 diagonal controls and all 275 in the 22 curved cases. Each flagged 32 of the 40 additional moving Cb marks. Local caught 21 of 27 at CRF 29 and 11 of 13 at CRF 38. Track caught 27 and 5 respectively. Both left 45 modified and 62 ambiguous additions among 382 proposals. Direct lost two correct additions. These earlier cases informed the thresholds.

**Independent check.** We froze the three rules before testing a different vertical motion path, rotating spokes, moving edges and a graphic shared by both streams. Other cases change only one stream with a moving Cb or Cr stamp, weaker color, a fixed stamp, a short burst or a single picture every five frames. Each of ten variants was encoded at H.264 CRF 30 and 39 against a CRF 20 reference. All include a six-picture cut.

| Additional proposals on 20 held-out comparisons | Unique retained | Unique lost | Modified flagged | Modified remaining |
|---|---:|---:|---:|---:|
| Before the color check | 56 | 0 | 0 | 92 |
| Direct | 52 | 4 | 80 | 12 |
| Local | 55 | 1 | 76 | 16 |
| Track | 55 | 1 | 79 | 13 |

Track kept all 38 additional unique positions on the eight fully unmodified comparisons. It lost one in the burst case. The remaining 13 modifications were nine weak marks and four single-picture pulses. Local lost a correct position on a shared graphic. There were zero wrong-time or ambiguous additions here. All 92 modified additions came from CRF 30. No modified proposals at CRF 39 reached this stage, so these counts cannot establish rejection performance there.

**Keep alignment and fidelity separate.** On 966 eligible unique positions, native PHAlign recovered 545 and the shipped Rust paths recovered 725. They also aligned 260 and 484 modified pictures respectively at the intended time. Applying Track to the existing Rust map would flag 353 of those 484 but would also discard 31 correct positions, including 30 in the pulse cases. With the existing map held fixed, the diagnostic additions would bring unique coverage to 780 of 966 with Track, leaving 186 missed. This is one fewer correct proposal than before the check. The extra flags stay outside scoring. Next isolate codec residue in the unmarked pictures surrounding short color changes.

The two Rust front ends agreed on indices, timestamps, hash distances, step counts and all decoded output bytes in both orders. Reversing the inputs also reversed every diagnostic flag. Totals count each comparison once across both orders and reuse source material across variants. They describe only these generated challenges. Each JSON line uses the [six counts above](#protecting-visual-matches-when-sound-edits-arrive-late). Sum `sound` for original additions, each rule's `remaining` and `rejected` for the split, and `fixed_flagged` for the separate effect on shipped matches. For example, to reproduce the table, run the following from the same folder.

```sh
python3 - <<'PY'
import json
from pathlib import Path
rows = [json.loads(line) for line in Path('chroma-results/holdout.jsonl').read_text().splitlines()]
assert len({(r['case'], r['crf']) for r in rows}) == len(rows) == 20
for rule in ('direct', 'local', 'track'):
    kept = [sum(col) for col in zip(*(r[rule]['remaining'] for r in rows))]
    lost = [sum(col) for col in zip(*(r[rule]['rejected'] for r in rows))]
    print(rule, kept[0], lost[0], lost[2], kept[2])
PY
```

## Distinguishing a color pulse from compression residue

A small graphic can change one source picture while the compressed video shows differences in its neighbors too. Counting nearby changes can then flag an unedited picture and miss the actual pulse. This [experiment](pulse_hints.py) compares four additional rules with the earlier Track check. It leaves the Rust matcher, native filter and quality scores unchanged.

Use Python 3.10 or newer with assertions enabled, NumPy, FFmpeg with libx264 and the [pinned programs above](#run-the-comparison). Set `CLI` to the FrameAlign executable and `FF` to the patched FFmpeg executable. Run from the repository root with a new output folder.

```sh
mkdir pulse-results
for group in controls curved vertical phase fresh; do
    python3 -B crate-test/pulse_hints.py ../test-filter "$CLI" "$FF" "$group" > "pulse-results/$group.jsonl" || exit 1
done
python3 -B crate-test/pulse_report.py pulse-results
```

[The report](pulse_report.py) checks nine rule boundaries, group sizes, reversals on the boundary cases and proposal counts. The generator independently checks both input orders, original timestamps, picture indices, hash distances, steps across gaps, gap hints and decoded picture bytes between the CLI and Rust-backed FFmpeg filter. Native PHAlign runs separately. Counts below use each comparison once. The same source is reused across encodes. The original pulse at the default GOP also appears in the vertical group, so the tables are separate.

**What the detector sees.** Measure the [local chroma excursion](#can-nearby-color-changes-identify-a-small-overlay) at each 3 × 3 patch. Compare only excursions of the same sign and color plane, within six chroma samples along each axis and three pictures on both timelines. Store up to seven pairs of residual maps for this check. The test harness decodes the complete short clips.

* **Level** requires an excursion of at least 24 code values.
* **Peak** adds a prominence test. The current excursion must reach at least two thirds of the largest nearby excursion in another pair. This allows an isolated flash while suppressing weaker changes near it.
* **Both** flags a Level excursion or a Track excursion with a vote of at least 14 codes on each side in time.
* **Combined** applies the prominence test to Both.

**Known positions.** Only after testing the observed map and proposals in both orders, repeat the color checks on the complete edit map. This isolates the detector from missing correspondences. The `known` vectors measure flags, including their false positives. No known positions feed the search.

In the phase test the same 18 tiny Cb marks move one picture later. Both phases use the default H.264 GOP, a 12-picture limit and all-intra encoding at CRF 30. Across those six comparisons, Track caught 23/108 stamps and flagged 78/432 unmodified pictures. Level caught 108/108 with 15 false flags. Peak caught 108/108 with zero false flags. All-intra coding alone did not solve the problem. Track missed all 36 intra-coded stamps, while Peak found all of them.

We froze the rules before testing a new low-motion scene with two crossing traces, a moving graphic shared by both versions and a six-picture deletion. Five variants at CRF 28 and 36 used the default GOP and a 15-picture limit. The graphic, stamp colors, locations, dimensions and spacing differ from the phase test.

| Fresh cases at known positions | Modified | Track detected | Peak detected | Unmodified | Track false flags | Peak false flags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Strong isolated Cb or Cr pulses | 104 | 25 | 104 | 616 | 82 | 8 |
| Weak isolated Cr pulses | 52 | 0 | 0 | 308 | 0 | 1 |
| Sustained Cr mark | 132 | 132 | 123 | 228 | 4 | 0 |
| Shared graphic alone | 0 | 0 | 0 | 360 | 0 | 1 |
| All 20 fresh comparisons | 288 | 157 | 227 | 1,512 | 86 | 10 |

All ten Peak false flags occurred at CRF 36. Level detected nine more marked pictures overall but flagged 22 unmodified pictures. On the earlier curved motion cases, Both caught 32 of 40 extra moving marks while Peak caught only 14. Prominence helps isolated pulses but can hide real changes within a sustained run.

**Actual maps and proposed additions.** On the 20 fresh comparisons the Rust paths found 1,051/1,512 unique unmodified pairs, missing 461. Their 1,223 accepted pairs included 172 modified pictures at the correct time and zero wrong indices. Native PHAlign found 420 unique pairs, missed 1,092 and aligned 40 modified pictures with zero wrong indices in 460 accepted pairs. These are synthetic stress cases. Correct timing alone does not establish identical content.

The [two-candidate search](#protecting-visual-matches-when-sound-edits-arrive-late) proposed another 271 unique unmodified pairs and 73 modified pictures. No proposal had a wrong index or ambiguous copy. Each row tests a separate rule on those same proposals.

| Diagnostic | Correct proposals lost | Modified proposals caught | Modified proposals left | Correct pairs lost if also applied to the existing Rust map |
| --- | ---: | ---: | ---: | ---: |
| Track | 12 | 44 | 29 | 48 |
| Level | 9 | 62 | 11 | 8 |
| Peak | 6 | 61 | 12 | 3 |
| Both | 14 | 62 | 11 | 26 |
| Combined | 6 | 61 | 12 | 7 |

Peak retained 265 correct additions, but eleven weak pulses and one sustained mark also survived. With the shipped map held fixed that would leave 196 missed unique pairs. None of the additions is admitted for scoring. On the earlier 66 comparisons Peak retained all 800 correct additions, including the two late-audio recoveries and the position immediately before the burst. It still left ambiguous copies and modified pictures.

Use the report's `flagged` field for rejected additions and `fixed flagged` for the separate effect on shipped pairs. The [six vector fields](#protecting-visual-matches-when-sound-edits-arrive-late) keep ambiguity, changes and wrong timing distinct. Encoder versions can affect these counts.

## Can a one-frame color change disappear during encoding?

We changed exactly one source picture in each of 36 synthetic trials. **17 produced the same H.264 video bytes as their unmodified control.** The entire decoded YUV sequence was identical in those cases. A matcher looking at either delivery would receive the same visual evidence, even with unlimited lookahead.

Each 256 × 144 reference contains a moving trace and a shared graphic. Each delivery has a six-picture deletion. We lowered Cr on one rectangular patch at each of six consecutive positions in separate trials. The clean and modified deliveries used the same cut, sound, H.264 settings and one encoder thread. They differed only in the marked patch at input. The delivery used an 18-picture GOP limit, and the reference used CRF 20. We moved the edit from delivery index 27 through 32 at a fixed location. The comparison used the elementary video stream extracted with FFmpeg, excluding container metadata. Dimensions below are chroma samples at 4:2:0. Contrast is the change in 8-bit code values.

| Isolated change | Identical video streams at CRF 27 | Identical video streams at CRF 35 |
| --- | ---: | ---: |
| 2 × 2, contrast 12 | 6/6 | 6/6 |
| 3 × 4, contrast 24 | 0/6 | 5/6 |
| 6 × 6, contrast 48 | 0/6 | 0/6 |

This is an existence test on one generated scene. The relative frequency depends on the scene and encoder. The seven surviving medium changes are useful for testing sensitivity. In each one the decoded pixels in the patch changed, so the loss was measurable even after compression.

### A three-picture Rust diagnostic

[The Rust probe](chroma_triplet.rs) takes a sorted pair map with Cb and Cr planes. It reviews only consecutive runs in both inputs, skips endpoints and restarts at every index jump. It holds three pairs, including one future picture. The Python harness buffers complete short clips. During ordinary review the probe receives only the supplied pairs and their chroma. It has no access to the clean control or stamp coordinates. A separate evaluation feeds it the known positions to isolate the effect of missing pairs. It is separate from the installed matchers and cannot change scores.

For the first three rules, at each location calculate the absolute difference between the two sources. Subtract the larger difference at that location one picture earlier or later. Use 3 × 3 means on the native chroma grid or one sample on the 32 × 32 area-scaled grid used for matching.

* **Rise** requires an increase of at least eight codes.
* **Quiet** also requires the two flanking patch sums to agree on one side and an unchanged neighborhood of patch sums on the other. The neighborhood extends two patch positions along each axis.
* **Strong** requires at least 24 codes of difference, an increase of at least 12 codes and one source within four codes of both flanks.
* **Union** flags either Quiet or Strong. An edit counts as localized only if a winning patch overlaps its actual rectangle in the right plane. Thumbnail footprints use nominal area coverage.

In a separate run with known source positions, the thumbnail union localized 12/36 isolated edits, or 12/19 whose encoded video changed. It flagged none of 3,060 eligible unmodified centers. **With just the shipped Rust map**, 12 of the 19 surviving edits had consecutive matched neighbors. The check localized six of those 12. Missing neighbors and edits without visible evidence remain separate from detector misses.

### Wider controls

A grid on the same scene varied area and contrast independently with ten edits per delivery, both compression levels and a clean control per level. Of 180 edits, 77 decoded to the same complete picture and both immediate neighbors as the paired control. We retained those edits in the source totals.

| Thumbnail union on complete maps | Considered edits | Flagged | Localized | False flags on unmodified centers |
| --- | ---: | ---: | ---: | ---: |
| Earlier weak Cr pulses | 52 | 3 | 2 | 0/292 |
| Earlier strong Cb or Cr pulses | 104 | 87 | 87 | 1/584 |
| New area and contrast grid | 180 | 50 | 49 | 0/1,540 |

On the new grid, the same union rule run on full-resolution chroma localized 52/180 but flagged ten unmodified centers. An eight-code Rise alone on the thumbnails flagged 525 unmodified centers. The earlier strong-pulse example still has a false flag, so none of these rules is ready to make a scoring decision.

On the same 20 new comparisons the shipped Rust map covered 962/1,620 eligible unmodified pairs, leaving 658 missed. There were zero wrong indices among 1,070 accepted positions, including 108 modified pictures at the intended time. Native PHAlign covered 344/1,620, leaving 1,276 missed with zero wrong indices among 380 accepted positions, including 36 modified pictures. The generated timings and repeated sources do not estimate accuracy on arbitrary footage.

### Can four small changes help?

The initial Union check missed all seven surviving medium edits. In a quiet area, compression can move the changed color *closer* to the reference. A minimum difference between A and B then works against us.

**Tile** looks for a change within one input over time. All four samples in a 2 × 2 thumbnail square must change by at least two codes in the same direction and return to their earlier values. The other chroma plane in the same square must stay still. On the opposite input, both planes must stay still across the square and a two-sample border. We rank each square by its weakest shift and use the first maximum in plane and raster order. **Combined** flags Union or Tile. One flag can point to a different part of the picture, so we report both flags and localizations.

This rule was developed after examining the seven misses. With complete timing it localized **5/7** of them. Together the rules localized **17/19** surviving edits. With the actual Rust map, Combined localized **10/19**. Seven edits lacked consecutive context on that map. These are edit detections on a development scene. The number of accepted pairs stayed the same. Neither rule flagged an unmodified center in the 36 single-edit trials.

On the 180-edit grid with known timing, Combined flagged 56 edits and localized 55, up from 50 flagged and 49 localized. No unmodified centers were flagged. With the shipped map alone, the improvement was smaller, from 25 to 26 localized edits out of 90 with consecutive neighbors.

On the previous weak-pulse set the combined check localized four of 52 instead of two, with no false flags in 292 unmodified centers. On the strong set it localized the same 87 of 104 but increased false flags from one to **two of 584** unmodified centers. Both would remove correct pairs from the shipped map. This is why the new test stays diagnostic.

After freezing both rules we generated two fresh textures, switched from decreasing Cr to increasing Cb, introduced a brief shared graphic, and used CRF 25 and 34. Twelve additional comparisons included four clean controls. The GOP limits were 16 pictures on the trace and 23 on the pan. We changed a 3 × 4 patch by 24 or 48 codes at ten positions in each edited delivery. Eleven of the 80 edited pictures decoded exactly like the corresponding picture in the paired clean encode. The table keeps those eleven in the denominators.

| New scene with known timing | Source edits | Union localized | Combined localized | Combined false flags |
| --- | ---: | ---: | ---: | ---: |
| Moving trace over a held background | 40 | 16 | 17 | 0/476 |
| Panning texture | 40 | 3 | 3 | 0/476 |

On the panning scene the Rust matcher found all 500 eligible pairs and placed all 40 modifications at the right time. The color check still localized just three. A fixed screen location rarely stays quiet as the image moves. The next test should follow the same patch through motion and measure false alarms on clean pans.

Across both final scenes, the shipped Rust map had 745 correct unmodified pairs, 62 correctly timed modifications and zero wrong indices in 807 positions. It missed 255 of 1,000 eligible pairs. With that map alone, Combined localized eight of the 80 source edits and flagged zero of 668 unmodified centers. The two-candidate search proposed 229 correct additions and 14 modifications. Combined localized four of those 14 and flagged none of the 175 correct additions it could check. The other 54 correct additions lacked the required neighbors. Ten modifications would still pass an exclusion based on this signal alone.

### Reproduce the visibility checks

Use the [pinned source and programs](#run-the-comparison), Rust, Python 3.10+, NumPy and a regular FFmpeg with libx264. We ran FFmpeg 9.0.1 and FrameAlign 0.3.0-alpha.9-bridge.12. Set `CLI` and `FF` to the matching standalone and patched FFmpeg executables. From the repository root, use a fresh directory for the temporary build and JSON rows.

```sh
set -e
out=$(mktemp -d)
# If needed, build the pinned CLI alongside the probe.
if [ -z "${CLI:-}" ]; then
    cargo build --locked --release --manifest-path ../test-core/Cargo.toml --bin framealign --target-dir "$out/core"
    CLI="$out/core/release/framealign"
fi
rustc --edition 2021 -Dwarnings --test crate-test/chroma_triplet.rs -o "$out/check"
"$out/check"
rustc --edition 2021 -Dwarnings -O crate-test/chroma_triplet.rs -o "$out/review"
for group in late prior new single extra; do
    python3 -B crate-test/triplet_check.py ../test-filter "$CLI" "$FF" "$out/review" "$group" > "$out/$group.jsonl"
done
python3 -B crate-test/triplet_report.py "$out"
```

[The generator](triplet_check.py) checks both input orders, CLI and filter correspondence, timestamps, distances, gap steps, gap hints and full decoded bytes. Swapping inputs must preserve the reported location and magnitude and reverse the signed difference. All generated Rust and proposed indices must be correct before interpreting a temporal signal. Native PHAlign runs separately.

[The report](triplet_report.py) separates `alone` (shipped pairs only), `fixed` and `extra` (existing and proposed centers with neighbors from their combined map), and `known` (complete source positions for evaluation). An absent center is unreviewed. No proposed additions enter the shipped map. The 38 single-edit group rows include two clean controls. The two late-audio comparisons are regression checks. Both protected proposals survived. Only one had the two neighbors required for this test. The file `extra.jsonl` contains the final two independent scenes. Its row fields follow the same map conventions. Test counts reuse sources, and encoder builds can affect the output.

## Following a color patch through a pan

In the [earlier pan](#can-four-small-changes-help) the matcher placed every edit at the correct time. The thumbnail check localized only three of 40. We tested whether tracking the background helps distinguish a one-picture color change from ordinary motion.

Each pan has two clean comparisons and four modified comparisons, with ten edits per modified delivery. We froze the new rule on the first pan before testing another texture in the opposite direction. The second pan also changes the color plane, sign, shared graphic, encoder settings and cut position. Each row counts the forward comparison once. The input swap is a consistency check.

| Scene and method | Localized / 40 source edits | Localized / edited pictures that changed after encoding | False flags / 476 clean centers |
| --- | ---: | ---: | ---: |
| First pan, previous thumbnail Combined | 3 | 3/33 | 0 |
| First pan, stationary 3 × 3 patch | 15 | 15/33 | 37 |
| First pan, estimated motion | 12 | 12/33 | 0 |
| Reverse pan, previous thumbnail Combined | 3 | 3/36 | 3 |
| Reverse pan, stationary 3 × 3 patch | 21 | 21/36 | 69 |
| Reverse pan, estimated motion | 14 | 14/36 | 8 |

A changed picture differs in decoded YUV bytes from a clean encode at that time. Adjacent edits or encoder decisions can affect those bytes. Localization requires a winning patch in the edited plane overlapping the marked rectangle. Neither motion run flagged any of the eleven marked pictures that decoded exactly like the clean control. A stationary check flagged one such picture on each pan and pointed to the wrong location once on the first pan.

The stationary and motion rows use the same full-resolution detector, which isolates the effect of following the background. Motion reduced false alarms and missed some real edits. It retained all six locations the thumbnail rule found across the two pans. The estimated vector agreed with the background translation on all 516 centers in each pan. Supplying the true vector on the first pan gave the same counts. All twelve first-pan detections came from the 26 changed patches off the moving band. All seven touching that band escaped detection.

**Why this stays experimental.** The reverse pan at CRF 36 accounts for all eight motion false flags. They recur at only three delivery positions across reused encodes. The other chroma plane had a mean absolute error of 9.00–22.44 codes at those locations versus 2.22–5.22 at the six localized edits at that quality. This observation came after testing. The marks change only one plane, so it needs independent controls with both planes changed.

**Timing and fidelity.** On each pan, the Rust CLI, Rust-backed FFmpeg filter and native PHAlign found 500/500 unique unmodified pairs with zero wrong indices among 540 accepted positions. The other 40 positions had source edits. The eight false flags on the second pan would remove eight correct pairs if used as a veto. We made no change to matching or scoring.

On the held-background trace the Rust paths missed 255/500 eligible pairs with zero wrong indices in 267 accepted positions. Native PHAlign missed 392/500 with zero wrong in 120. With the Rust map alone the motion check localized five of 12 modified centers with both neighbors. In the joint map it caught four of 14 modified additions and flagged none of 229 correct additions. Only 11 modified and 175 correct additions had both neighbors. Both protected late-audio proposals survived the separate regression test. Only one had both neighbors.

### Run the motion check

Use the [same pinned programs](#reproduce-the-visibility-checks) and set `CLI` and `FF`. From the repository root run

```sh
set -e
out=$(mktemp -d)
rustc --edition 2021 -Dwarnings --test crate-test/pan_patch.rs -o "$out/tests"
"$out/tests"
rustc --edition 2021 -Dwarnings -O crate-test/pan_patch.rs -o "$out/pan"
rustc --edition 2021 -Dwarnings -O crate-test/chroma_triplet.rs -o "$out/tile"
for group in pan trace late reverse; do
    python3 -B crate-test/pan_check.py ../test-filter "$CLI" "$FF" "$out/pan" "$group" > "$out/$group.jsonl"
done
python3 -B crate-test/pan_report.py ../test-filter "$out/tile" "$out/pan" "$out"
```

[The Rust probe](pan_patch.rs) keeps three consecutive matched pairs and clears its history on a gap. Each input estimates translation separately from the flanking luma pictures. It minimizes absolute differences clipped at 32 on a seven-pixel grid over integer shifts of up to six pixels per axis per frame. Ties and disagreements abstain. A half chroma sample uses linear interpolation along that axis.

At each 3 × 3 chroma patch, take the smaller signed excursion from the two motion-adjusted neighbors, limited by the current difference between inputs. Subtract the opposite input’s largest change from its neighbors. Both this result and the distance beyond the opposite picture’s 7 × 7 local range must reach ten codes. Rank by the smaller margin, checking both sides. The probe leaves a three-sample border for motion.

[The harness](pan_check.py) buffers the short generated clips, checks original times, indices, distances, steps, gap hints and picture bytes between the Rust front ends, and reverses both inputs. [The report](pan_report.py) checks the counts, compares the old and new locations and measures the other chroma plane for investigation. A missing counter means zero. The `alone`, `fixed`, `extra` and `known` views use the [previous map conventions](#reproduce-the-visibility-checks).

## Testing both chroma planes during a pan

Can a second color channel help distinguish a small edit from compression noise? On the reverse pan, checking for little change in the other channel removed all eight false alarms but also lost one of 14 correct detections. We used that scene to choose the threshold. We then froze the rule and tested two new generated pans.

Each pan has an independently moving band, a shared graphic and a six-frame cut. At each of two H.264 qualities we compared an unmodified delivery and four variants with ten small edits each. We changed Cb alone, changed both channels in opposite directions, changed both in the same direction or added a brightness change to the opposite shifts. These are 20 comparisons of two source scenes. We count each comparison once and check the reverse order separately.

| Rule on new pans | Edits localized / 149 changed pictures | Flags elsewhere in a changed picture | False flags / 1,560 clean centers |
| --- | ---: | ---: | ---: |
| Motion check alone | 57 | 7 | 48 |
| Require little change in the other channel | 11 | 0 | 10 |
| Require coherent shifts in both channels | 41 | 3 | 16 |
| Accept either condition after motion | 52 | 3 | 26 |

The combined check reduced false alarms from 3.08% to 1.67% but missed five more edits. At CRF 26 it localized 36/77 changes with 5/780 false alarms. At CRF 37 it localized 16/72 with 21/780 false alarms. Requiring a quiet second channel alone missed every one of the 114 changed pictures with edits in both channels. **The detector remains experimental.** Using it to reject pairs would discard correct pictures.

**Timing and fidelity.** On the new pans, the CLI, Rust-backed FFmpeg filter and native PHAlign each recovered all 1,640 eligible unmodified pairs with zero wrong frame indices among 1,800 accepted positions. The other 160 positions were edited at the source. At 11 of those positions the entire decoded delivery picture matched a clean encode at that time. None of the rules flagged those 11. A difference in decoded bytes can also reflect encoder decisions elsewhere. Localization requires an overlap with the edited rectangle in the correct color channel. The detector needs both neighbors, so the 80 clean endpoints around starts, cuts and ends are outside its denominator.

**Recovery controls.** The Rust matcher still found 245/500 eligible pairs on the earlier held-background trace. The extra search proposed 229 further correct pairs alongside 14 modified pictures. Only 175 correct and 11 modified additions had both neighbors. The combined check localized four edits and flagged none of the correct additions. Neither protected late-audio recovery was flagged, though only one had both neighbors. Proposals stay outside quality metrics.

### Reproduce the two-channel test

Use the [pinned programs and prerequisites](#reproduce-the-visibility-checks) with `CLI` and `FF` set. Run from the repository root.

```sh
set -e
out=$(mktemp -d)
rustc --edition 2021 -Dwarnings -O crate-test/pan_patch.rs -o "$out/pan"
for group in pan reverse trace late east south; do
    python3 -B crate-test/plane_check.py ../test-filter "$CLI" "$FF" "$out/pan" "$group" > "$out/$group.jsonl"
done
python3 -B crate-test/plane_report.py "$out"
```

[The test](plane_check.py) keeps the [motion detector](pan_patch.rs) unchanged. At its winning 3 × 3 patch, the quiet rule allows a mean absolute error of up to six codes on the other chroma plane. The second rule requires the absolute mean signed shift on each plane to reach ten codes and at least twice the mean absolute luma error over the corresponding 6 × 6 region. These two conditions cannot overlap. [The report](plane_report.py) checks that their counts add up, compares timing in both directions and separates the known map, released pairs and extra proposals. Run with Python assertions enabled.
