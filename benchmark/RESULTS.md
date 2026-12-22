# Alignment Benchmark 1.0 · Initial results

[Current Beta 3 work order](https://github.com/groovybits/videobench/blob/main/RELEASE.md#beta-3-to-stable) · [Later full evaluation](experiments/geometry/) · [Paired controls](experiments/brackets/paired/)

**Ensomnia Labs · December 21, 2026 · Alignment Benchmark 1.0**

[Reproduce the experiment](README.md) · [Frozen protocol](https://github.com/groovybits/ffmpeg-phalign/tree/3ead8d2d3577ea5a4eba769ecfc163d641fbc418/benchmark) · [Case ledger](evidence/cases.csv) · [Counts and build IDs](evidence/summary.json)

**The largest gap is finding enough correct pairs.** The regional build kept all of Beta 2’s correct pairs on these short clips. It recovered 43 additional pairs on the core evaluation and 53 on Crowd. It added no other pairs. Timing errors already present in Beta 2 remain. The two most effective ways to make this test easier would be to omit quiet sources and skip rate conversions. We are keeping both in the test.

## How to read the numbers

We ran 397 comparisons on 13 source files, with two additional sources reserved. Each comparison ran in both orders with two builds, giving **1,588 CLI versus FFmpeg checks**. On the normalized input pairs, the graph and Rust CLI agreed on coordinates, distances, step counts, timestamps, gap hints and output pixels. Neither build changed its coordinates when we swapped inputs. Only the forward direction contributes to the totals below.

Coverage asks how many uniquely assigned source instants the matcher recovered. Strict precision asks how many emitted pairs earned that credit. Both are important. Declining to match a difficult clip preserves precision and can leave a user with no measurement at all. This is a deliberately demanding recipe mix. It cannot estimate the probability of success on a typical viewer’s video.

| Source group | Cases | Eligible | Beta 2 correct | Regional correct | Regional precision | Added / lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core development | 111 | 9,678 | 4,408 | 4,486 | 98.20% | 78 / 0 |
| Core evaluation | 146 | 12,764 | 5,491 (43.02%) | 5,534 (43.36%) | 98.29% | 43 / 0 |
| Crowd development | 70 | 6,172 | 3,677 | 3,678 | 98.00% | 1 / 0 |
| Crowd evaluation | 70 | 6,172 | 2,441 (39.55%) | 2,494 (40.41%) | 98.42% | 53 / 0 |

Across the 216 evaluation comparisons, 178 had at least one unique target. Only 15 of those recovered all eligible coordinates without any other output. **60 of 178 produced no pairs**. Recovery after cuts, substitutions, freezes or other edits failed to find three consecutive correct pairs in 7 of 28 core and 4 of 14 Crowd trials. The second column below shows why a single rate hides so much.

| Evaluation source | Regional correct / eligible | Added over Beta 2 |
| --- | ---: | ---: |
| Crew | 2,001 / 3,086 | 15 |
| Foreman | 1,954 / 3,086 | 28 |
| News | 1,452 / 3,086 | 0 |
| Container | 123 / 3,086 | 0 |
| 486-line football, assumed BFF | 4 / 420 | 0 |
| Active portrait | 2,244 / 3,086 | 53 |
| Quiet landscape | 250 / 3,086 | 0 |

The six progressive inputs supply the same 35 recipes. The football recording supplies only the six native field cases. Its source metadata is contradictory. Keep this diagnostic separate from experiments where we deliberately wove every row. The footage samples are few and the repeated transcodes are correlated.

## Which changes hurt

The following counts group the six progressive evaluation sources by operation. They describe one run of the regional build on each rendition. No comparison is counted twice within a row.

| Operation | Correct / eligible | Observation |
| --- | ---: | --- |
| FFV1 identity | 720 / 720 | Lossless control |
| Ordinary AVC | 468 / 720 | Three additional pairs were one frame off on Container |
| Severe AVC compression | 64 / 720 | CRF 38 |
| HEVC Main 10 round-trip | 445 / 720 | Explicit conversion to 8-bit before matching |
| Downscale and restore | 438 / 720 | 256×144 → 128×72 → 256×144 |
| Drop one frame | 462 / 714 | An exact ID is required across the edit |
| Drop 48 | 252 / 432 | Short clip gap test |
| Foreign insert | 450 / 720 | No foreign pictures accepted |
| Replayed segment | 340 / 576 | Another 50 landed on valid repeated copies |
| 30→25 | 256 / 600 | Nearest original picture |
| Variable timestamps | 247 / 540 | Two cadence changes and an offset |
| 59.94→29.97 | 58 / 360 | Every other picture |
| Linear interpolation | 18 / 720 | Only retained originals can earn credit |
| Motion interpolation | 24 / 720 | Same retained instants as the linear control |
| Double-rate bwdif, both orders | 840 / 1,440 | Constructed MPEG-2 interlace |
| Double-rate yadif, both orders | 825 / 1,440 | Same woven inputs |
| Single-rate bwdif, both orders | 109 / 720 | One field instant per input picture |
| Reversed field order | 65 / 1,440 | Strictly increasing maps can recover at most 720 |
| Logo and ticker | 0 / 720 | No accepted pairs |
| Altered levels and saturation | 0 / 720 | No accepted pairs |
| Weak mixtures | 376 / 582 | 83 of 138 injected mixtures were also accepted |

The 3:2 repeat test has no unique singleton targets. It recovered **0 of 720** source instants even when any legitimate copy counts. Burned and softened comb cases have two field contributors. No such pair was accepted. A matcher returning nothing does not establish that it detected combing. No unrelated, inserted or blackout slot was accepted out of 1,008 such slots. More varied negatives are needed.

Of 8,164 accepted pairs across the two evaluation groups, 8,028 were strictly correct. The other 136 comprise **83 mixtures, 50 on-time repeated copies and 3 wrong-time pairs**. A repeated copy can be useful for playback without establishing a unique quality comparison. The 83 mixtures are the largest current risk for quality scoring. They are a much smaller problem than missing coverage for alignment.

## Format tests outside the main totals

### Transport streams and active picture

The [transport audit](evidence/transport.json) uses 21 cases each on Bus and Foreman. MPEG-TS inputs carry 90 kHz timestamps, separate origins at 3 and 7 seconds and a five-picture edit. Standard cases compare MPEG-2 with AVC. Odd 719×479 pictures use AVC 4:4:4. We exercised 352×240/288, 352×480/576, 480×480/576, 544×576, 640×480, 704×480/576, 720×480/486/576 and 768×576. These are controlled encodes of progressive pictures.

| 704×480 operation | Bus | Foreman |
| --- | ---: | ---: |
| Both resized | 43 / 43 | 43 / 43 |
| One resized, one center cropped by 8 pixels per side | 5 / 43 | 16 / 43 |
| Both given the same center crop | 43 / 43 | 43 / 43 |

Matching the known aperture recovered **65 missing pairs** in this control, with no wrong pairs. This used the authored crop. Automatic aperture detection remains open. Regional mode refused four unequal-size cases and the odd-size case per source. Both tools agreed on those refusals. The Beta 2 path admitted them. Pixel and timing consistency passed on admitted cases.

### Depth, luminance and HDR

[Conversion audit](evidence/conversion.json) · [Fixed-light transform](colour.py) · [Known-answer tests](test_colour.py)

On 11 Main 10 transcodes in the forward direction, Beta 2’s direct CLI and graph shared 904 coordinates. The CLI alone selected 20, the graph alone selected 6, and **116 shared coordinates had different fingerprint distances**. Conversion before thumbnail generation differs from scaling at native precision. The research CLI explicitly refused the 10-bit side. A common explicit 8-bit decode eliminated all three disagreements for both builds, including 910 shared Beta 2 pairs and 914 regional pairs. That demonstrates comparable input preparation. It does not establish that the discarded bits are unimportant.

On four actual 10-bit PQ sources, we encoded a half-width, half-height HEVC version, removed three frames from its proxy, then tested the same 45 remaining instants. The table shows correct regional pairs. No wrong-time pairs were emitted in these twelve trials.

| Source | PQ code values on both | PQ versus transformed | Both transformed |
| --- | ---: | ---: | ---: |
| Quiet portrait, development | 29 | 0 | 32 |
| Active landscape, development | 45 | 0 | 41 |
| Quiet landscape, evaluation | 22 | 0 | 0 |
| Active portrait, evaluation | 44 | 6 | 45 |

A common transfer matters. A single global transform still loses the quiet landscape. Retain the original information for comparison. The experiment treats SDR white at 100 cd/m² and HDR diffuse white at 203 cd/m² as comparable. It uses a fixed highlight roll-off, linear-light resize and limited-range BT.709 proxies. It assumes stable tags and ignores dynamic metadata. Only PQ was exercised on the real HDR sources. HLG has synthetic controls.

### Quality at the original display resolution

[Research results](evidence/quality.json) · [Beta 2 results](evidence/quality-beta2.json) · [Generator](quality.py)

Both patched FFmpeg builds measured the same 37 known pairs of a generated 1080p SDR sequence after a three-frame deletion. We used the [3.2.1 release](https://github.com/Netflix/vmaf/releases/tag/v3.2.1), the [v1.0.16 1080p model](https://github.com/Netflix/vmaf/blob/v3.2.1/resource/doc/models_v1.md), [No Enhancement Gain](https://github.com/Netflix/vmaf/blob/v3.2.1/resource/doc/models_v0.md) and the legacy default. The upstream [build definition](https://github.com/Netflix/vmaf/blob/v3.2.1/libvmaf/meson.build) reports 3.2.0 inside this release. All three scores are explicit. Use NEG for comparisons where enhancement gain should be suppressed.

| 1080p display input | VMAF v1 | NEG | Legacy | Mean pHash distance in bits |
| --- | ---: | ---: | ---: | ---: |
| Native AVC | 96.26 | 93.83 | 94.83 | 0.081 |
| Upscaled 720p | 87.42 | 82.14 | 85.38 | 0.108 |
| Upscaled 480p | 78.78 | 71.13 | 74.52 | 0.216 |
| Full range misread as limited | 84.78 | 87.29 | 100.00 | 0.135 |
| Corrected range | 96.25 | 93.83 | 94.83 | 0.081 |
| Chroma removed | 95.55 | 93.83 | 94.83 | 0.081 |
| Native, deliberately paired by index | 41.72 | 58.62 | 59.72 | 1.216 |

The range error raised mean squared luma error from 3.06 to 138.71. Removing color left legacy VMAF, NEG and pHash unchanged. V1 has chroma features but fell by only 0.71 in this example. Keep the separate chroma measurements. These are SDR quality controls with known coordinates. No HDR quality score or general accuracy rate follows from them.

### Did the platforms produce the same numbers?

Two independent checks show where variation enters the process.

* **Identical input bytes.** We generated eight 1080p raw frame pairs with integer arithmetic. Both SHA-256 digests matched. The Mac command-line scorer and both patched FFmpeg builds returned the same per-frame values. The [Linux calibration](https://github.com/groovybits/ffmpeg-phalign/actions/runs/50898269750) agreed with [the Mac baseline](calibration/expected.json) on all 24 scores within the preselected 0.01-point tolerance. The [Linux values](evidence/calibration-linux.json) differ by at most 0.000046 points for v1 and zero at the reported precision for NEG and legacy.
* **Regenerated encodes.** The [Linux benchmark image](https://github.com/groovybits/ffmpeg-phalign/actions/runs/50896386747) built both pinned pairs, ran 12 unit tests and reproduced the quality experiment with FFmpeg 7.1.6 as its fixture generator. The Mac used FFmpeg 9.0.1. The largest difference across the six [Linux](evidence/quality-linux.json) and [Mac](evidence/quality.json) profile means was 0.39544 points for v1 on restored 480p. This test allows the encodes, scaler and platform to differ. It cannot attribute the change to one component.

The [native VideoBench image](https://github.com/groovybits/videobench/actions/runs/50897027443) checked the full aligned graph on 47 expected pairs, including model names, CAMBI, mixed depth and unsupported transfer. The [web player image](https://github.com/groovybits/videobench/actions/runs/50897588184) displays these reports. Scoring remains in the offline analysis image.

## RC1 work order

The initial priorities below are historical. The [numbered delivery plan](https://github.com/groovybits/videobench/blob/main/RELEASE.md#beta-3-to-stable) now assigns them to Betas 3 through 8 and RC1.

1. **Stop wrong scores first.** Reproduce the three one-frame slips on quiet AVC and the 83 accepted weak mixtures. Distinguish a repeated copy from a unique observation. Verify zero new errors and preserve every good coordinate by source and direction.
2. **Standardize the pictures used for matching.** Make range, matrix, transfer, field order, active aperture, pixel aspect and depth explicit in both adapters. Retain original PTS and original samples for quality. Compare conservative alternatives on quiet exposure changes. Test ticker masking with a full-picture veto on unrelated programming.
3. **Recover the cadence.** Estimate phase across repeats, dropped frames and interpolated slots using timestamps and independent regions. Keep two-field mixtures and interpolated pictures out of exact-pair quality input. Require bounded lookahead for live operation.
4. **Test the whole chain before a candidate.** Add disjoint real captures with hard telecine, mixed cadence, field edits, fades, contrast changes, real tickers, device VFR, packet loss, 33-bit timestamp wrap, discontinuities, segment splices, different GOPs and long missing sections. Add low-light, animation, screen content and sports. Exercise 4K, HFR, HLG, PQ and SDR cross-grades with appropriate quality models. Test audio drift, silence, alternate commentary and feed substitution separately. Measure peak memory, startup delay and relock time for live streams. Check the five projects together before tagging RC1.

The 13 opened sources are now regression material. Leave the two reserves unused until a candidate and scoring changes are locked. Require fresh external confirmation for any claim of general improvement. Keep public release results separate from private operational testing.
