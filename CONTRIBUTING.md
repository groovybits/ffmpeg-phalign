# Contributing to FFmpeg-PHAlign

Maintaining a release? Follow the [branch, verification and handoff steps](RELEASING.md).

Start with a graph or log line you can explain in a few frames. For example, after trimming the first frame from the candidate, which reference frame should reach the metric first?

## Run a local check

Clone your fork, create a branch and work from the repository root. Rust 1.75 or newer with Cargo is enough to check the graph helpers, log parser, source registration and Rust examples.

```sh
cargo test --locked --offline
```

For a change to the C matcher, use a C compiler, Make, curl, patch, tar with XZ support and Python 3.10+. The script downloads and verifies FFmpeg 9.0.1 by default. Set `FFMPEG_ARCHIVE` to a local source archive for an offline build.

```sh
sh build.sh
python3 test_exact_gap.py ./ffmpeg-phalign
```

[test_exact_gap.py](test_exact_gap.py) generates six pictures and checks both output streams byte for byte. Look for `PASS` after the trim, repeat, missing-frame and plane-change checks.

## Find the code

- [lib.rs](lib.rs) builds filter graphs and parses pair records. [vf_phalign.c](vf_phalign.c) contains the C `phash` and `phalign` filters.
- [vf_framealign.c](vf_framealign.c) connects FFmpeg to the shared [FrameAlign core](https://github.com/groovybits/framealign). [af_audioalign.c](af_audioalign.c) handles audio matching.
- For the Rust-backed filter, use the [combined build](README.md#rust-and-c-filters-together). Pass the printed executable path and matching FrameAlign CLI path to [test_cli_defaults.py](test_cli_defaults.py) to compare pair maps in both orders.

## Share a change

Tests for input timestamps, pixel formats, repeated pictures and unequal output lengths are welcome. For a pull request, tell us which filter changed and what you checked. For a report, include the build version, filter graph, expected pair indices and the counts that reached each output.

Use generated clips. Remove private recordings, local paths, credentials, tokens and signed URLs from examples and logs.

[Report a problem](https://github.com/groovybits/ffmpeg-phalign/issues/new/choose) · [Project wiki](https://github.com/groovybits/ffmpeg-phalign/wiki) · [Perception Studio discussions](https://github.com/groovybits/videobench/discussions)
