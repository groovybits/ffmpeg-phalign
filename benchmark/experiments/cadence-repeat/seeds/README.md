# Finding the first match in a low-motion 4:5 conversion

Christi Kennedy · Ensomnia Labs · December 21, 2026 · RC1 research

The opening Akiyo clip produced no scored matches after a lossy 24 to 30 fps conversion. Under the same settings, the new pass found **three verified source pictures at CRF 16**, plus 42 unscored timing suggestions. CRF 23 still produced zero verified pairs. [The preceding experiment](../#separating-rate-conversion-from-compression) isolates why we tested this combination.

## Results

Both builds used regional, cadence and conditional file recovery. This differs from the earlier file-only baseline. We counted each original once, with either legitimate delivery eligible for repeated pictures. Each row represents one input order. The reverse runs returned the same coordinates after transposition. The CLI and patched FFmpeg agreed on the pairs, distances, pixel hashes of both output streams, and reported hint fields and times.

| Clean encodes | v37 | v38 | Additional valid hints | Wrong / lost |
|---|---:|---:|---:|---:|
| Akiyo opening, CRF 16 | 0/48 | 3/48 | 42 | 0 / 0 |
| Akiyo opening, CRF 23 | 0/48 | 0/48 | 41 | 0 / 0 |
| Crew opening, CRF 16 and 23 | 68/96 | 68/96 | 0 | 0 / 0 |
| Four more Akiyo windows, CRF 16 | 3/192 | 9/192 | 132 | 0 / 0 |
| One more Crew window, CRF 16 | 38/48 | 38/48 | 0 | 0 / 0 |
| **All nine clean encodes** | **109/432** | **118/432** | **215** | **0 / 0** |

Coverage on the nine clean encodes increased from 25.23% to 27.31%. These are two selected titles with correlated renditions. The additional windows were used during development. They cannot establish a field accuracy rate. The clean generated 24 to 30 fps example remains 48/48.

| Group | Cases | Eligible originals | v37 | v38 | Hints outside exact truth |
|---|---:|---:|---:|---:|---:|
| [Two openings, including a Crew blend control](results/opening.jsonl) | 5 | 228 | 104 | 107 | 0 |
| [Additional windows, including eight directional blends](results/additional.jsonl) | 13 | 323 | 41 | 47 | 293 |
| [Offsets, freezes, phase changes, cuts, other content and blends](results/edits.jsonl) | 14 | 473 | 0 | 13 | 83 |
| [Channel timing and one-copy changes](results/planes.jsonl) | 46 | 2,178 | 0 | 113 | 46 |
| [Single-picture interventions](results/isolated.jsonl) | 76 | 3,572 | 0 | 213 | 73 |
| [Previous generated cases](results/generated.jsonl) | 21 | 825 | 730 | 730 | 0 |

The 175 comparisons yielded 348 extra correct pair decisions and zero incorrect or lost pairs. Many cases alter one picture in the same scene. The 348 decisions include repeated observations of the same source pictures. Across these checks **495 of 6,046 unscored timing suggestions** fell outside exact identity truth, including altered exposures. They stay out of both output pins and quality scores.

## Timing evidence and picture evidence

For short completed files with an empty, entirely ambiguous map, [the shared Rust pass](https://github.com/groovybits/framealign/blob/7fe17d9f5de4d72533848f32f4689a4e88ca43dd/seed.rs) first checks the clocks. Clear nearest-picture votes on 32×32 luma and two color planes must agree on a shift and repeat position. Each candidate needs support on both sides. A five-original neighborhood must agree before scoring, and this pass only scores single deliveries. The existing repeat pass still handles gaps between established matches.

We model the integer pixel change that one percent of either neighboring original would produce. The decoded residual must favor the center over those perturbations. Separate color checks prevent a picture with shifted Cb or Cr from passing on luma alone. An earlier trial accepted a 1% blend at source 39 in the window starting at 120. A consistent directional bias across the sequence now blocks that addition. The normal exposure, motion, replay and chroma screens also review the proposed anchors.

The accepted zero-based Akiyo pairs are (18, 23), (26, 33) and (36, 45). Each maps a single delivery to its source. **Forty-five originals remain unscored.** Three matches cannot support a representative quality claim for this clip.

## Where the image loses the answer

We tried all 94 in-range adjacent donors on the opening 48 Akiyo originals, one source ID per encode. Eighteen one-percent mixes changed no input byte after rounding. We retained original identity in those cases and ran the remaining 76 interventions. Among the 76, 14 produced byte-identical MP4s, including identical decoded samples. Twenty-two interventions affecting 20 distinct source IDs produced identical complete thumbnail sequences. The counts overlap.

Under a strict rule against accepting any altered picture in this exact set, a deterministic comparison using only those thumbnails cannot safely distinguish more than 28 of the 48 clean IDs. The byte-identical controls rule out at least 14 IDs even with decoded pictures. These limits depend on the source, encoder and truth definition. They do not predict the number of matches achievable in another video.

## Replay

Use Python 3.10 or later, a full FFmpeg with libx264 on PATH, and separate builds using [the parent build instructions](../#reproduce). Keep the full encoder on PATH. Each build folder must contain `framealign` and its paired `ffmpeg`, including the framehash muxer and settb filter.

| Build | FrameAlign | FFmpeg adapter |
|---|---|---|
| v37 | 56032d0f55d0a1dcc35945d7aad9c1332ad9b05a | 1df1aca82ea2b79b64243b72ae66907bdc01d99e |
| v38 | 7fe17d9f5de4d72533848f32f4689a4e88ca43dd | 444380f58b6f3d586db64df99a2ac0832a12fb3b |

Run these commands from this directory. Set BASELINE and TRIAL to the absolute v37 and v38 build directories. The first command checks the saved rows without any network access. The full replay downloads about 87 MiB of public non-reserve Xiph inputs, verifies both hashes and maintains a 13 GiB free-space floor. Existing verified files can be reused. Different encoder builds may affect rounding and results.

```sh
python3 -IB verify.py
export PYTHONPATH="$PWD/../../..:$PWD/.."
python3 -B download.py cache
python3 -B run_seed.py --cache cache --baseline "$BASELINE" --trial "$TRIAL" --out replay --jobs 2
python3 -IB verify.py replay
```

For just the five opening tests add `--group opening` to the runner and inspect the resulting `opening.jsonl`. The full verifier requires all groups. For standalone CLI and FFmpeg commands see the [adapter examples](https://github.com/groovybits/ffmpeg-phalign/blob/444380f58b6f3d586db64df99a2ac0832a12fb3b/BRIDGE.md#low-motion-45-recovery).
