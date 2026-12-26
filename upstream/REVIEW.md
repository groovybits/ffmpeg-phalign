# FrameAlign filter review checklist

**Status** Local engineering prototype. No RFC or patches submitted. The architectural questions below are open. Product releases remain independent of upstream review.

## Further local checks

The [extended generated trials](optional/ACCURACY.md) compare recovery profiles against known source identities, including repeated occurrences. A separate external-library revision improves replay screening when explicitly enabled. The filter defaults, ABI, and historical baseline below remain unchanged. The new [libavfilter queue test](queue.c) covers stalled inputs, cancellation during collection and failure to allocate the first feature buffer. Cancellation within a running match and other allocation failures still need review.

## Reproducible baseline

| Component | Identity |
| --- | --- |
| Matching core and installed C ABI | FrameAlign `270c98f09296b5ddedf60e5a98b92bb1d1852daa`, package 1.0.0, ABI 1.0 |
| FFmpeg base | `5545e6cd2054927c0e8d2c91860907c42902fac8` |
| Adapter repository before this prototype | `29d18d2806141951bdca4cc433a7b98c06785e9d` |
| Platform | macOS arm64, Apple Clang 21.0.0, rustc 1.100.1, pkg-config 3.0.6 |
| Inputs | Generated entirely with the [local checks](README.md) |

### Completed checks

- [x] All 486 core Rust tests including doctests and all five adapter crate tests passed. C99 and Rust clients produced the same 11 pair triples for a known drop. The C ABI checks passed with the installed archive and shared library.
- [x] Configure accepted the package and rejected both a missing package and a test descriptor advertising 0.9.9. Explicitly disabling the dependency with the filter requested left both configuration symbols off.
- [x] Minimal shared and archive-only FFmpeg builds registered a single optional `framealign` filter. The shared libavfilter directly linked the versioned library. The [independent consumer](consumer.c), linked only to libavfilter and libavutil, drained all candidate pictures before the reference and verified both sets of indexes and times.
- [x] All 406 FATE cases enabled by the minimal static configuration passed. This count includes two new tests. The drop reference is the CRC of the original source with picture 5 omitted on both sides. The flat reference has no pictures. Both references were generated without the matcher.
- [x] [Generated integration checks](check.py) passed for both builds. These compare original picture bytes in both input orders, trim either or both outputs, verify missing, negative, repeated and reversed timestamps, change time bases, remove stale fields and preserve unrelated tags. Empty input and flat pictures yielded no pairs. The filter rejected full range and 2049 frames per input.
- [x] Reapplying the source and patch on a clean checkout reproduced the tested diff. FFmpeg's patch checker ran with GNU tools inside Debian. The one-time scaler initializer was marked `av_cold`. The remaining naming hits were prose and build rules. Two comment hits describe loops inside functions. The generated filter list references `ff_vf_framealign`, the graph writes the status out-parameter and both state flags change from zero to one. The other reported identifiers were error macros or words in the manual. Review again on the final patch series.
- [x] [Sanitizer and parity checks](VALIDATION.md) passed locally, including early graph teardown, missing-symbol rejection and rejection of runtime ABI 2. All 32 CLI, combined and prototype maps agreed. Their ordinary profile missed 720 of 2,684 unique correspondences after long inserts or lead-ins. No false matches appeared in these generated cases.

### Resource measurements

One local run of [measure.py](measure.py) with the minimal static FFmpeg build. Two separate 30 fps test generators avoid sharing picture storage. Each process used one filter graph thread. Latency runs from process launch to the first directly flushed metadata record. It includes source generation and analysis. RSS covers the whole process, including FFmpeg buffers. These measurements do not predict live or file-decoding latency.

| Input size | Frames per side | Seconds at 30 fps | First row, ms | Total, ms | Peak RSS, MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 640×360 | 582 | 19.40 | 234.0 | 259.1 | 446.1 |
| 1280×720 | 145 | 4.83 | 162.9 | 174.6 | 420.8 |
| 1920×1080 | 64 | 2.13 | 150.9 | 160.3 | 413.2 |
| 3840×2160 | 16 | 0.53 | 165.0 | 175.8 | 427.0 |

All four comparisons paired every picture. Adding one picture per side failed before any output in all four cases. The cap is 268435456 combined pixels and 2048 pictures per input. Full batch buffering makes the filter unsuitable for long clips or live recognition. A pixel limit cannot guarantee an absolute memory ceiling when frames have padded strides, side data or large shared backing buffers.

## Questions for architectural review

1. Is a short, bounded batch filter useful on its own? Would reviewers prefer bounded lookahead with recovery across boundaries or a two-pass analysis and reusable selection map? Keep the batch baseline for comparison while this remains open.
2. Is an optional installed dependency with a C99 header, pkg-config and an ABI major check acceptable? Which minimum options and formats should the first patch support?
3. Is a pair-index analysis timeline appropriate, or should outputs follow the reference clock? Would reviewers prefer metadata only? What should represent unmatched ranges and a completely empty map?
4. Should frame reuse remain a separate profile? If enabled later, how should consumer weighting, clone ownership and unique coverage per input be expressed?

## Remaining work before submission

- [ ] Review the library and filter license declarations, dependencies, generated fixture rights, contribution provenance, AI assistance and authorship. Confirm a responsible maintainer, release and security response policy, and a distributable tagged library package. Obtain human sign-off.
- [ ] Rebase on then-current master. Exercise normal default builds, Linux GCC and Clang, x86-64 and ARM64, and other intended targets. Extend sanitizer coverage to those platforms and test allocation failure, mid-analysis cancellation, queue pressure, stalled inputs and early errors. Inspect Rust panic and allocation abort boundaries.
- [ ] Expand accuracy tests to include per-side coverage, timing error, discontinuities, scene cuts, variable frame rates and more varied compression and content. Compare index and timestamp pairing, signature detection, external-map selection, PHAlign and the CLI with equivalent settings. Verify embedded, browser and application parity separately. Publish only redistributable generated fixtures and reviewed aggregates.
- [ ] Review precision, range and color negotiation before extending formats. Prioritize 10-bit 4:2:2 and 4:2:0. Validate interlace, scaling and colorimetry. Keep original scoring pictures separate from matching thumbnails.
- [ ] Resolve upstream scope before any streaming redesign. Preserve one-to-one map semantics for existing consumers. Define stable report transport, repeated index handling and coverage accounting before exposing alternate profiles.
- [ ] Obtain approval for an architectural RFC. Use the [FFmpeg contribution guidelines](https://ffmpeg.org/developer.html) and [FATE guidance](https://ffmpeg.org/fate.html) for later review. Split the reviewed changes into logical patches and rerun the full applicable build, test and patch checks.
