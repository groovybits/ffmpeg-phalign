# Does sound help find a picture after a cut?

This diagnostic compares the released FrameAlign profile to two experimental searches. Both keep every released pair. Picture search tries a second visual guess where possible. Assisted search can redirect that same slot using an audio fingerprint. Each proposal still needs reciprocal picture evidence. Neither experiment changes the CLI, FFmpeg filter or quality measurements.

## Test plan

Before the first comparison, we froze [the generator](beta_cases.py), its [manifest digest](beta_cases.sha256) and the existing [two-candidate rule](dual_hints.py). The digest covers the uncompressed source bytes, picture IDs, audio edits, compression settings, measures and hashes of all three selection helpers. This is a local freeze, with no external registration. The comparison code gets decoded pictures, clocks, existing matches and timing hints. Only the evaluator sees the original identities.

- **Beacon** has a small moving light over a stationary textured background in the central section. **Traffic** has textured layers moving in different directions.
- Twelve versions of each source include an intact control, joint cut, picture-only and sound-only cuts, a delayed sound edit, silence, replacement audio, two cuts, a 144-picture insertion, a replay, a 5% blend and a 30 to 15 fps conversion. These are 24 generated comparisons from two sources. Many source pictures occur in multiple comparisons.
- The inputs use 256 × 144 H.264 at CRF 20 and 33 with lossless mono 48 kHz synthetic noise. These measurements do not establish accuracy on real programs, music, speech, lossy soundtracks or live feeds.
- The evaluator checks decoded PCM and compares CLI and Rust-backed filter pairs, distances, clocks, steps, gap hints and output pixels. Both input orders run independently. In each direction it checks that both experimental arms have equal candidate budgets.
- Eligible pictures are unique common source identities before compression. Altered pictures count separately even if encoding hides the change. A pair at another source time counts as wrong. A pair naming the correct repeated picture is ambiguous. Every missing eligible pair counts as missed.

## First run

The two experimental approaches both used 963 primary and 915 secondary candidate slots across the reciprocal searches. Sound redirected 74 secondary slots. All 24 comparisons returned the same pairs when reversed. We count each comparison once.

| Source | Search | Eligible | Correct | Missed | Altered | Ambiguous | Wrong time |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Beacon | Released | 944 | 599 | 345 | 7 | 12 | 0 |
| Beacon | Picture | 944 | 722 | 222 | 7 | 12 | 0 |
| Beacon | Assisted | 944 | 743 | 201 | 7 | 12 | 0 |
| Traffic | Released | 944 | 928 | 16 | 10 | 0 | 0 |
| Traffic | Picture | 944 | 928 | 16 | 10 | 11 | 0 |
| Traffic | Assisted | 944 | 928 | 16 | 10 | 11 | 0 |
| Both | Released | 1,888 | 1,527 | 361 | 17 | 12 | 0 |
| Both | Picture | 1,888 | 1,650 | 238 | 17 | 23 | 0 |
| Both | Assisted | 1,888 | 1,671 | 217 | 17 | 23 | 0 |

Unique picture coverage rose from 80.88% to 87.39% with the experimental picture search and to 88.51% with sound. All 21 gains from audio came from **one comparison**. On Beacon converted from 30 to 15 fps, coverage improved from 8/45 to 29/45. No correct picture proposals were lost to sound. Both experimental searches added 11 ambiguous replay positions to the 12 already present. All three accepted 17 of the 20 modified pictures. These risks keep the additional proposals out of scored output.

### Recovery by cut

The entries give the delay to the next correct picture in 30 Hz ticks. The columns group the two diagnostic arms because they produced identical delays at every edit. Two delays in a cell follow the cuts in chronological order. A dash marks the interval inside an insertion or replay with no eligible pairs.

| Edit | Beacon released | Beacon picture or assisted | Traffic, all three |
| --- | ---: | ---: | ---: |
| Joint | 7 | 1 | 0 |
| Picture only | 7 | 1 | 0 |
| Sound only | 0 | 0 | 0 |
| Picture then delayed sound | 7, 0 | 1, 0 | 0, 0 |
| Picture with silence | 7 | 1 | 0 |
| Picture with replacement audio | 7 | 1 | 0 |
| Two joint cuts | 7, 7 | 2, 0 | 0, 0 |
| 144-picture insertion | —, 43 | —, 43 | —, 0 |
| Replay | —, 10 | —, 3 | —, 0 |
| Joint cut before weak blend | 14 | 1 | 0 |

The longest observed wait after shared material resumed was 43 pictures (1.43 seconds). The extra search uses a ±64-picture band, so the 144-picture displacement is outside its range. The intact control and the rate conversion have no authored cuts.

## Reproduce

The first run used FFmpeg 9.0.1, Python 3.14.7 and NumPy 2.5.2. The raw manifest is deterministic. Different codec builds may change decoded pictures and scores.

Use the [build instructions](README.md#run-the-comparison) with the bridge.12 tools, Python 3.10+, NumPy and a system FFmpeg with libx264. From this directory set `FILTER` to the research filter checkout and `CLI` and `FF` to the two built executables.

```sh
python3 -B beta_cases.py --check
python3 -B -m unittest test_beta_cases
python3 -B beta_eval.py "$FILTER" "$CLI" "$FF" > scores.json
```

Run `python3 -B beta_cases.py` for the full manifest. The optional `--smoke` on the last command runs just two comparisons. The [full evaluator](beta_eval.py) emits both orders, per-source counts, gains and losses, as well as delays by edit on the original B timeline. A delay is the time to the first eligible hit before the next edit in 1/30-second ticks. A null delay means no hit in that interval. Check the eligible count to distinguish a missed recovery from an interval with nothing in common. This is a position measurement. It does not measure processing latency or sustained lock.

## Conditional file recovery

The same compressed fixtures also check the separate bridge.13 file mode in both input orders. The control applies the same five enhanced checks in all three configurations. It uses no sound. Run this follow-up with the newer native builds.

    python3 -B check_file_holdout.py "$FILTER" "$CLI" "$FF"

Local tracking found 1,468 of 1,888 eligible pairs. Both unconditional relock and file recovery found 1,527. File recovery added eight correct pairs on Beacon and 51 on Traffic after the long insertion. It made no other additions and retained all local matches. It skipped the index on nine comparisons, retried thirteen without changing the map and improved two. Every mode still included 17 altered and 12 ambiguous pairs, with zero wrong-time pairs. This profile does not resolve an incorrect match already accepted during the first pass. This is a follow-up using the same material, not another independent holdout.
