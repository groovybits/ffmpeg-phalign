# Why two paths through the same matcher returned different pairs

Christi Kennedy · Ensomnia Labs · December 22, 2026 · Beta 7 diagnostics

The [12 harder edits](FIRST.md#measured-first-pass) gave VideoBench 530 correct pairs and the Rust and FFmpeg file tools 485 each. The net difference of 45 hid **58 gains and 13 losses**. Replacing one path with the other would drop good matches.

## The input that changed the decision

[Picture preparation](pixel-path.cjs) · [Rust driver](pixel-bridge.rs) · [Results](pixel-results.json) · [Profile check](pixel-check.cjs)

The test holds the files, timestamps, comparison options and Rust code fixed. It changes which 32×32 gray and color planes go into the file API. For every input set, the native library and the pinned WebAssembly module agreed on every index and distance in both directions. The paired CLI and FFmpeg filter agreed on the full native result. The browser packing code also reproduced the recorded Chrome and Firefox maps exactly. This isolates the difference from browser capture, JavaScript scheduling and playback.

| Input to bounded file API | Correct / 638 | Gained vs full native | Lost vs full native | Shared pairs with a different distance |
| --- | ---: | ---: | ---: | ---: |
| Native FFmpeg area scaling | 484 | 0 | 1 | 0 |
| Native gray, browser color | 484 | 0 | 1 | 0 |
| Browser gray, native color | 530 | 58 | 13 | 183 |
| Browser gray and color | 530 | 58 | 13 | 183 |
| Exact area average of Y then range expansion | 484 | 0 | 1 | 0 |
| Expand and round each Y sample before averaging | 489 | 15 | 11 | 40 |

All rows also returned the same two incorrect and one ambiguous positions. Browser gray alone reproduced every browser pair and distance. Native gray with browser color reproduced every native file API row. The native path scales Y from the decoded picture. The browser path integrates decoded RGBA, rounds the three channel averages and computes gray from those averages. This identifies the gray plane as the deciding input here. The experiment does not attribute the effect to a particular rounding or clipping step. These cases share one pattern, with only nine distinct gained and five distinct lost coordinates.

The remaining single-pair difference is in the profile. On the long hold, the basic file API and the file tools without full-resolution recovery returned 33 correct pairs. Enabling cadence alone also returned 33. Full-resolution regional recovery restored reference 73 to delivery 35 at distance 2, giving 34. Both orders passed the [CLI, filter, source timestamp and output pixel checks](first-native.py). No profile change is proposed.

## What motion tracking caught

[Tracker](motion-review.cjs) · [Fixtures](motion-trial.cjs) · [Decisions](motion-results.json)

We revisited the 16 proposals that survived the [earlier temporal check](FIRST.md#testing-the-short-gaps). For each 8×8 patch we searched the preceding and following pictures using a shared displacement for both decks. The search moves at most four pixels horizontally and vertically. A color residual must depart from both neighbors by more than a local allowance for motion, texture and noise. All decisions agreed with the decks reversed.

| Decisions offered for review | Fixed position flagged | Tracked position flagged |
| --- | ---: | ---: |
| Five edits that changed decoded pixels | 4 / 5 | 5 / 5 |
| Eight clean pictures | 5 / 8 | 6 / 8 |
| Three edits with byte-identical clean encodes | 3 / 3 | 3 / 3 |
| Later visible edits | 3 / 6 | 3 / 6 |
| Later clean pictures | 1 / 5 | 2 / 5 |

**Reject this veto.** It would discard six of eight clean proposals in the earlier group. Each byte-identical case also flagged its indistinguishable clean counterpart. The later group used 24 new trials across six other positions with new compression settings. Only 11 passed the prior proposal rule, so the last two rows measure those 11.

## Change a picture where the first pass actually left a hole

[Actual maps](dual-results.json) · [Driver](dual-map.cjs) · [Targeted changes](pixel-challenge.cjs) · [Results by position](counter-results.json)

The earlier hidden-decision controls test a hypothetical gap. With **no decision hidden**, the two file tools and the web path already returned the changed pictures as matches in all 8 earlier and 18 later replacements. Both found all 760 and 1,134 unique pairs respectively. Those contexts give a retry no chance to distinguish good and bad additions. The wrong pictures are counted separately using exact pre-encode identity.

We then checked one to four picture holes in actual maps. A first rule checked regional agreement and searched 16 neighboring pictures for alternatives. A second also checked how the patch changed across adjacent anchors. The strict trial required that second rule and an independent match at exactly the same coordinates from the other pixel path. The two paths share a matcher. Agreement is correlated evidence.

| Group and map | Base correct / eligible | Base wrong / returned | Temporal additions good / wrong | Strict additions good / wrong |
| --- | ---: | ---: | ---: | ---: |
| 12 original harder edits, native | 485 / 638 | 2 / 488 | 117 / 0 | 48 / 0 |
| Same edits, web | 530 / 638 | 2 / 533 | 79 / 0 | 12 / 0 |
| 12 additional ramp and quiet-bar tests, native | 618 / 712 | 3 / 621 | 9 / 0 | 6 / 0 |
| Same additional tests, web | 621 / 712 | 3 / 624 | 14 / 0 | 3 / 0 |
| 24 targeted changes, native | 1,017 / 1,296 | 8 / 1,025 | 180 / 6 | 69 / 2 |
| Same targeted changes, web | 1,107 / 1,296 | 10 / 1,117 | 120 / 7 | 6 / 2 |

Native means the Rust CLI and Rust-backed FFmpeg filter checked together. Web means the packaged comparison and thumbnail functions on FFmpeg-decoded RGBA, with no browser capture. Each order is checked and counted once. Existing pairs never move. The first two rows each include one ambiguous base return. No additions were ambiguous.

The final 24 deliveries each changed a rectangle at one of eight previously proposed sites using a shade, tint or bright change. We reran both matchers from scratch. The strict rule still offered two wrong additions on each path. One web error, right-24-shade, had a byte-identical MP4 to the clean delivery. All four wrong additions count. The proposals stay out of the application and the fixed score.

## Reproduce

Use the [previous experiment setup](FIRST.md#reproduce), including its verified maps.json, FFmpeg 9.0.1, Node 24 and the same PLAYER and BUILD. Set CORE to [the pinned FrameAlign checkout](https://github.com/groovybits/framealign/tree/6117138ec8f0f28098c8e4709f9ea8c7b0402038). The diagnostic driver was compiled with Rust 1.100.1. Run from this directory.

```sh
set -eu
rustc --edition=2021 -O --crate-type rlib --crate-name framealign "$CORE/bridge.rs" -o "$out/libframealign.rlib"
rustc --edition=2021 -O --extern framealign="$out/libframealign.rlib" pixel-bridge.rs -o "$out/pixel-bridge"
set -- "$PLAYER" "$BUILD" "$out/pixel-bridge" "$out/maps.json"
node pixel-path.cjs "$@" pixel-results.json
node pixel-check.cjs "$BUILD" pixel-results.json "$out/maps.json"
node motion-trial.cjs motion-results.json
node dual-map.cjs "$@" dual-results.json
node pixel-challenge.cjs "$@" counter-results.json
python3 -IB pixel-tally.py
```

[Offline counts](pixel-tally.py) need only Python 3.11 or later and the saved JSON files. Omit the final expected JSON argument on each of the four result generators to inspect new output. The checks use temporary generated material. No private media or reserve sources are required.
