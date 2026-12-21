# Can we recover more frames near the end of a clip?

Christi Kennedy · Ensomnia Labs · December 20, 2026

A pair of consecutive matches can have the right timing even when one picture contains part of the previous frame. A tail extension found two correct pairs and made no wrong proposals on the first 68 comparisons. When I deliberately blended pictures at promising positions, the same rule proposed **nine correct pairs and 14 wrong ones** on 25 targeted comparisons. I kept all proposals out of scoring. No accepted pair was added or lost.

## What survived compression?

On two generated scenes I compared each blend with an unmodified copy encoded at the same quality, with the same trim and timestamps. Six of the 24 edits produced **byte-for-byte identical decoded video across the entire clip**. Both FFmpeg builds gave the same bytes. Lossless encoding preserved all six edits, and at least one sample in the 32 × 32 thumbnails differed for each of those six clips.

| Scene | Lossy x264 setting | Edits indistinguishable after decoding | Other edits with a decoded difference |
| --- | --- | --- | ---: |
| Shoal | CRF 31 | Single frame and three-frame run at 1% | 10 |
| Bounce after a six-frame trim | CRF 36 | Single frame and two-frame run at 1% and 2% | 8 |

For example, a 2% blend changed 146 input samples on each of two bounce frames. Lossless thumbnails still differed by 12 and seven samples. After the lossy encode the entire decoded sequence matched the clean transcode. A matcher receiving only these pixels and timestamps has no evidence to distinguish those two histories. This does not establish identical bitstreams or a general threshold for blend visibility.

Six of the 14 wrong proposals under the consecutive rule came from identical decoded clips. The other **eight** came from clips with an observable difference somewhere. In seven of those eight, even the proposed frame differed from its clean transcode. That leaves a concrete detection problem. A difference from a clean control is useful for measurement, but that control usually won't be available to a running filter.

## How the trial works

The [Rust diagnostic](https://github.com/groovybits/framealign/blob/7cc1d8e0787a41df809ddee0bb23630a57433065/tail_probe.rs) uses the shared context matcher with replay screening enabled. It starts only if the last two accepted pairs have the same offset and are at most eight positions apart. It tries the next 32 positions at that offset, without chaining proposals. Each center must be ambiguous on both sides, pass the duplicate and replay checks, and have a mean64 distance of at most eight bits.

Each row below adds a requirement to the one above it. Counts are additional correct / wrong candidates. None hit ambiguous repeats.

| Requirement | First 68 | Targeted 25 |
| --- | ---: | ---: |
| Luma trajectory and three correlated changes | 29 / 5 | 128 / 42 |
| Cb and Cr also favor that trajectory | 7 / 1 | 21 / 34 |
| Projected offset within 1/8 frame for all three changes | 4 / 0 | 17 / 24 |
| At least two adjacent positions pass | 2 / 0 | 9 / 14 |

The four luma grids must each agree to within two levels RMS. The center and the last three positions must beat one-step alternatives by more than 5% in squared error. The center checks later neighbors only where they exist. The offset estimate projects the spatially centered difference onto the mean of the two incoming changes. The result is a fraction of a frame. Input timestamps are checked separately. The proposal span is bounded. The existing batch matcher still needs both clips.

## Actual frame maps

The first group includes eight late restarts on two earlier scenes, then 60 tests on a moving needle, a crawl and a bouncing object after the background settles. They include intact clips, trims, drops, holds, copied material and blends. The targeted group adds a clean shoal and 24 deliberate edits at 1, 2, 5, 10, 15 and 25 percent. It reuses successful regions to stress the rule. Neither group estimates prevalence on broadcast material.

| Group and implementation | Unique correct | Missed / eligible | Wrong / accepted | Repeated, ambiguous |
| --- | ---: | ---: | ---: | ---: |
| First 68 · Rust CLI and Rust FFmpeg | 4,063 | 501 / 4,564 (10.98%) | 229 / 4,298 (5.33%) | 6 |
| First 68 · native PHAlign | 3,329 | 1,235 / 4,564 (27.06%) | 213 / 3,542 (6.01%) | 0 |
| Targeted 25 · Rust CLI and Rust FFmpeg | 1,067 | 819 / 1,886 (43.43%) | 0 / 1,067 | 0 |
| Targeted 25 · native PHAlign | 588 | 1,298 / 1,886 (68.82%) | 0 / 588 | 0 |

Ground truth is the pre-encode edit schedule. A unique pair has one occurrence of the same unmodified source ID on each side. Repeated IDs count separately. A blend has no single correct ID, even if encoding hides it. Every wrong accepted pair in these trials involved a blend. Incorrect pairs can coexist with misses. The denominator for wrong pairs includes all emitted pairs, including ambiguous repeats.

The shared Rust maps matched in both input orders for all 93 comparisons. Tests compare indices, distances, steps, original PTS and the decoded YUV bytes emitted on both lanes. Native PHAlign uses a 32-frame window with SADD and checks the reverse map separately. The Rust profile uses relock, texture, blend guard, context and replay screening. These are research settings.

## Reproduce

[Frame maps and proposals](tail-probe.json) · [Decoded differences and hashes](tail-visibility.json) · [Recount](verify_tail_probe.py) · [Generator](test_tail_probe.py) · [Visibility test](test_tail_visibility.py)

Run the recount with Python 3.10 or newer. It checks the stored schedules, pair ordering, proposal bounds and totals. To verify the pixels, regenerate the experiment. Follow the [bridge build](BRIDGE.md#reproduce-the-build) first, setting `CLI` and `FF` as shown. The Rust revision below adds only the standalone probe to that build's source.

```sh
python3 verify_tail_probe.py
git -C ../framealign-core switch --detach 7cc1d8e0787a41df809ddee0bb23630a57433065
rustc --edition 2021 --test ../framealign-core/tail_probe.rs -o probe-tests
./probe-tests
rustc --edition 2021 -O ../framealign-core/tail_probe.rs -o tail-probe
python3 test_tail_probe.py "$CLI" "$FF" ./tail-probe regenerated.json
python3 test_tail_visibility.py "$FF" regenerated-visibility.json
cmp regenerated.json tail-probe.json
cmp regenerated-visibility.json tail-visibility.json
```

The fixtures are 256 × 144, 8-bit YUV420P at 30000/1001 fps. The reference uses x264 CRF 0, the other stream CRF 22, 31 or 36, with the veryfast preset and one encoding thread. Results here used FFmpeg 9.0.1, NumPy 2.5.2 and Rust 1.100.1 on Apple silicon. Codec builds can change the exact decoded bytes. The visibility file records differing sample counts by zero-based frame number, and SHA-256 over all decoded YUV bytes in display order. Empty difference maps mean every sample agreed.
