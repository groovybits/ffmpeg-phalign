# Finding motion on a mostly static background

A moving patch can occupy only a small fraction of a picture. This Python experiment looks for initial frame correspondences using that changing area. It has no timing hints, known offset, edit list or motion mask. The scorer alone sees source identities.

## Method

For each input, subtract the temporal mean at every sampled location. Keep locations whose luma standard deviation exceeds four code values in either video. Normalize each residual image to unit length and compare it with every image on the other side. Require reciprocal best cosine similarity of at least 0.70 and a minimum lead over both runners-up.

Use the frames before and after each proposed pair to estimate fractional displacement. The motion vector is the average centered temporal difference of the two normalized sequences. Divide the dot product of the pair residual and motion by the squared motion magnitude. Reject a large absolute displacement and require two other surviving proposals on the same diagonal within three positions. No intermediate matches are inferred.

The pilot requires a lead of 0.06 and an absolute displacement no greater than 0.08 frame. A second profile chosen on ticks relaxes those limits to 0.03 and 0.10. Both profiles were frozen before testing the orbit scene.

## Results

Each scene has 505 eligible pairs per compression level across eight cases. The cases include a clean encode, three blends, edits, repeated pictures, a short offset change and disjoint sampling. Exact matches count once after checking both input orders. A repeat has no unique partner and a blend has no exact partner.

| Samples | Profile | Ticks correct / 1,515 | Orbit correct / 1,515 | False accepts |
| --- | --- | ---: | ---: | ---: |
| 128 × 72 | Pilot | 414 | 768 | 0 |
| 128 × 72 | Relaxed | 533 | 825 | 1 |
| 32 × 32 | Pilot | 0 | 639 | 0 |
| 32 × 32 | Relaxed | 0 | 724 | 0 |

The larger grid averages 2 × 2 cells of decoded luma. The smaller grid uses FFmpeg area scaling to gray as in the CLI. Range conversion also differs, so this comparison cannot isolate the effect of grid size alone.

At CRF 25 the pilot on the larger grid found 69 of 80 clean ticks pairs. On the dropped-frame ticks case it found 57 of 73 pairs at all three reference-minus-candidate offsets, +4, +6 and +7. The relaxed profile accepted the repeated orbit picture at reference 39 and candidate 40 at CRF 36. Neither profile accepted a disjoint or blended picture in these runs. Neither recovered any pairs at CRF 43.

The experiment uses entire clips and exhaustive search. Its output is a set of candidate anchors, with no guarantee of global ordering. Live use would require bounded history, checks for repeated content and control of comparison costs. The two scenes are regression cases, and their results cannot estimate accuracy on independently sourced footage.

## Reproduce

Use NumPy, Python 3.10 or newer, and FFmpeg with FFV1 and libx264. Run beside test_context.py, test_detail.py and test_paired_zoom.py with a new output filename.

```sh
python3 -B test_local_patch.py new-results.json
```

[Per-case results](patch-results.json) record correct, missed and wrong pairs, accepted blends and offset counts. Offsets use reference index minus candidate index.
