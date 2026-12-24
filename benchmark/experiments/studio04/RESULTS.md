# Native frame matching on 386 fixed comparisons

We compared [the 0.3.0 baseline](https://github.com/groovybits/videobench/blob/suite-v0.3.0/tests/suite/RC1.md) with [FrameAlign development revision dafd1d9](https://github.com/groovybits/framealign/tree/dafd1d954afe02e0ea36bc1f96efbc04d309e056). Both the CLI and the Rust-backed FFmpeg filter used regional recovery on completed files. We used the development cases to choose the changes, then ran the fixed evaluation. [Repeat the checks](README.md#review-the-fixed-comparisons).

| Set | Comparisons | Eligible pairs | 0.3.0 | Candidate | Gained | Missed | No pairs despite targets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 176 | 15,365 | 9,737 (63.37%) | 11,136 (72.48%) | 1,399 | 4,229 | 13 of 144 |
| Evaluation | 210 | 18,354 | 10,675 (58.16%) | 11,704 (63.77%) | 1,029 | 6,650 | 28 of 172 |
| All | 386 | 33,719 | 20,412 (60.54%) | 22,840 (67.74%) | 2,428 | 10,879 | 41 of 316 |

All 20,412 previous pairs retained their distances. No new wrong or duplicate pairs were accepted. All 70 comparisons with no eligible targets returned empty maps. Of 10,879 misses, at most 9,439 could fit alongside the accepted pairs. At least 1,440 would require changing those pairs or violating playback order. Room in the timeline does not establish a match.

We count each case once, with every unique original picture pair as a target. Repeated or inserted pictures do not earn extra credit. Each direction had to agree on pair indices, timestamps, distances, steps and decoded output on both pads. An unresolved frame alone cannot establish that an encoder dropped it. Results on these short, normalized files do not predict accuracy on arbitrary footage, live feeds, the browser thumbnail matcher or the C phalign filter.

## Results by condition

Each cell shows correct pairs before → after, followed by the eligible count. A dash means that the condition is absent. Zero targets means the correct action is to return no pairs.

| Recipe | Development | Evaluation |
| --- | ---: | ---: |
| `30_to_25` | 232 → 452 / 500 | 256 → 483 / 600 |
| `ad_insert` | 489 → 489 / 600 | 456 → 456 / 720 |
| `avc` | 544 → 553 / 600 | 579 → 627 / 720 |
| `bff_burn` | 5 empty maps, zero targets | 6 empty maps, zero targets |
| `bff_bwdif` | 465 → 535 / 600 | 537 → 552 / 720 |
| `bff_single` | 125 → 125 / 300 | 194 → 194 / 360 |
| `bff_soft` | 5 empty maps, zero targets | 6 empty maps, zero targets |
| `bff_wrong` | 0 → 189 / 600 | 37 → 93 / 720 |
| `bff_yadif` | 394 → 512 / 600 | 523 → 555 / 720 |
| `blackout` | 427 → 435 / 480 | 457 → 496 / 576 |
| `clock_drift` | 508 → 508 / 600 | 471 → 471 / 720 |
| `crushed` | 168 → 274 / 600 | 105 → 170 / 720 |
| `downscale` | 523 → 536 / 600 | 560 → 569 / 720 |
| `drop_one` | 478 → 478 / 595 | 462 → 462 / 714 |
| `freeze` | 485 → 495 / 535 | 517 → 558 / 642 |
| `gap_48` | 277 → 277 / 360 | 258 → 258 / 432 |
| `half_rate` | 192 → 192 / 300 | 220 → 220 / 360 |
| `head_trim` | 368 → 368 / 445 | 349 → 349 / 534 |
| `hevc10` | 488 → 511 / 600 | 557 → 571 / 720 |
| `identity` | 600 → 600 / 600 | 720 → 720 / 720 |
| `levels` | 425 → 440 / 600 | 539 → 614 / 720 |
| `linear_2x` | 102 → 102 / 600 | 159 → 159 / 720 |
| `motion_2x` | 96 → 96 / 600 | 144 → 144 / 720 |
| `native_burn` | 1 empty maps, zero targets | 1 empty maps, zero targets |
| `native_bwdif` | 78 → 79 / 120 | 0 → 0 / 120 |
| `native_single` | 37 → 37 / 60 | 0 → 0 / 60 |
| `native_soft` | 1 empty maps, zero targets | 1 empty maps, zero targets |
| `native_wrong` | 4 → 4 / 120 | 0 → 0 / 120 |
| `native_yadif` | 82 → 85 / 120 | 4 → 4 / 120 |
| `pulldown_32` | 5 empty maps, zero targets | 6 empty maps, zero targets |
| `replay` | 389 → 389 / 480 | 391 → 391 / 576 |
| `tff_burn` | 5 empty maps, zero targets | 6 empty maps, zero targets |
| `tff_bwdif` | 450 → 539 / 600 | 545 → 554 / 720 |
| `tff_single` | 157 → 157 / 300 | 197 → 197 / 360 |
| `tff_soft` | 5 empty maps, zero targets | 6 empty maps, zero targets |
| `tff_wrong` | 0 → 203 / 600 | 28 → 134 / 720 |
| `tff_yadif` | 423 → 524 / 600 | 536 → 557 / 720 |
| `ticker` | 511 → 528 / 600 | 587 → 644 / 720 |
| `unrelated` | 5 empty maps, zero targets | 6 empty maps, zero targets |
| `variable_pts` | 220 → 424 / 450 | 287 → 502 / 540 |

## CPU time

Summed child CPU seconds over both input orders on this Mac for the CLI and filter invocations. Runs used the same encoder and probe versions. The candidate ran with up to four source jobs in parallel. These figures are workload observations, not wall-clock playback speeds or a controlled speed benchmark.

| Program | 0.3.0 | Candidate |
| --- | ---: | ---: |
| FrameAlign CLI | 202.43 s | 214.24 s |
| FFmpeg | 170.94 s | 184.45 s |
