# Can motion in a small area predict a blend?

Christi Kennedy · Ensomnia Labs · December 20, 2026

A ticker can move between two updates of the background. That makes a blend hard to spot by looking at the whole picture. In the [two clocks experiment](TWO-CLOCKS.md), the tile check detected some opposite-tick errors but missed every blend. I tested whether a shift estimated from neighboring pictures could predict the differences in a separate group of pictures.

**The new test found some blends. It missed every 5% blend under the two persistence rules.** These are warnings in a separate Rust experiment. The shared matcher, native PHAlign and the pictures used for scores are unchanged.

## What the warning measures

I split the existing 32 × 32 thumbnails into 16 regions. For each 8 × 8 region, I remove the mean of each color plane. A sample contributes only if the pixels in both streams move in the same direction by at least four luma levels per frame or one chroma level.

Each trial uses five disjoint groups of three frames, centered at −6, −3, 0, +3 and +6 relative to the proposed match. The centered change is half the difference between the next and previous values. Average that change across streams to estimate local velocity. Fit one signed delay to the differences between the streams using luma at −3 and +3. Pick one region using only that fit. Reversing the streams must negate the delay and preserve the region.

The test asks whether subtracting the predicted difference reduces squared error compared with assuming no shift. It requires at least a 5% reduction at the center, 5% over the outer groups and 2% on their combined chroma including the center. Moving pixels can also be affected by compression or a change of cadence. The fitted delay is measured in frames and does not equal a blend percentage.

## Results

I ran both input orders of the [original 56 comparisons](two-clocks.json) and 14 new comparisons with two diagonal ribbons over a slower pan. The earlier frame maps reproduced exactly. The new comparisons use a single new scene family, with the same seven edits and two compression settings. The matcher accepted 945 correct, 1,055 wrong and 27 ambiguous pairs on the first set. It accepted 313 correct, 266 wrong and 12 ambiguous on the new set.

| Warning condition | Wrong pairs flagged, earlier 56 | Correct pairs flagged | Wrong pairs flagged, fresh 14 | Correct pairs flagged |
| --- | ---: | ---: | ---: | ---: |
| One center | 238 | 23 | 60 | 5 |
| Three consecutive centers | 57 | 0 | 16 | 0 |
| Three centers within 17 consecutive matched pairs | 21 | 0 | 6 | 0 |

The first rule also flagged one ambiguous copy in the earlier set. The other rules flagged none. Three centers must select the same region and shift direction, with the largest absolute estimate at most twice the smallest. They require 17 pictures per side. The final rule additionally requires the entire 17-pair diagonal to be present. That leaves 1,012 of 2,027 accepted pairs available for testing on the earlier set and 220 of 591 on the new set.

| Wrong pair type | Flagged by three centers / accepted wrong, earlier 56 | Fresh 14 |
| --- | ---: | ---: |
| 5% neighbor mix | 0 / 359 | 0 / 117 |
| 15% neighbor mix | 8 / 352 | 11 / 95 |
| 25% neighbor mix | 10 / 227 | 5 / 44 |
| Opposite ticks | 39 / 93 | 0 / 0 |
| Edited restart | 0 / 24 | 0 / 10 |

The three-center warning caught 34 of 1,194 wrong pairs in the full-length blend cases across both sets. The stricter version caught 13. Neither is reliable enough to decide which pictures should enter a quality measurement. Three consecutive windows overlap. Their agreement cannot be treated as three independent trials. Compression can also produce a persistent shift.

## Reproduce

[Build bridge.9](BRIDGE.md#reproduce-the-build) and set CLI and FF to the resulting standalone and isolated FFmpeg executables. Use Python 3.10 or newer, NumPy, Rust, ffprobe and a separate FFmpeg with libx264. The first command only needs the Python standard library and the files in this branch.

```sh
python3 -B verify_local_delay.py local-delay.json
rustc --edition 2021 --test local_delay.rs -o test-delay
./test-delay
rustc --edition 2021 -O local_delay.rs -o local-delay
python3 -B test_local_delay.py "$CLI" "$FF" ./local-delay rerun.json
python3 -B verify_local_delay.py rerun.json
cmp local-delay.json rerun.json
```

The harness verifies paired indices, distances, original timestamps, cadence and every decoded output byte for the guarded CLI and Rust-backed FFmpeg path, and records native PHAlign separately. It checks both directions of every warning. Labels are generated before encoding. Changing the encoder can change the decisions. The diagnostic has bounded input per decision. The harness batches windows and the current FFmpeg bridge still needs the end of both inputs.

[Rust diagnostic](local_delay.rs) · [Generator and parity tests](test_local_delay.py) · [Source IDs, maps and warnings](local-delay.json) · [Independent recount](verify_local_delay.py) · [Earlier regional motion study](TILE-MOTION.md)
