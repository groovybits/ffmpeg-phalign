# Checking browser picture identity against FFmpeg

Christi Kennedy · Ensomnia Labs · Beta 7 research · December 22, 2026

[Bounded capture and window recovery](BOUNDED.md) · [Recorded measurements](results.json) · [Fixture generator and checks](prove.cjs) · [Browser experiment](clock.mjs) · [Native check](native.py) · [Fixed Beta 6 score](../beta6/RESULTS.md)

A browser can miss a presentation callback even when the underlying file has all its pictures. The [earlier test](https://github.com/groovybits/videobench/blob/63cbc51acb0fc2c536d80d21f352cc7addcd2e2f/tests/ui/CAPTURE.md) used FFprobe to supply packet coordinates to WebCodecs. This experiment reads the indexed MOV or MP4 directly in the browser. FFprobe independently checks the resulting table after the browser has decoded the pictures. No server decodes a file, and the browser gets no packet coordinates from the test driver.

[New output and cancellation checks](OUTPUT.md) verify pending reads, actual decoded dimensions and independent controls around a cut.

[Reversed field order](FIELD-ORDER.md) explains why 780 evaluation positions cannot fit even a perfect forward map. The [native research build](SWAP-NATIVE.md) recovered 229 evaluation pairs in Rust and FFmpeg. The clean H.264 controls still lack coverage at the edited positions.

[Tracing 28 changed-source returns](IDENTITY.md) distinguishes correct timing, the edit surviving compression and whether a warning points at the right place.

[Adjacent edits and same-clock recovery](FLANK.md) show why correct timestamps can coexist with changed pixels. [Local error history](HISTORY.md) tests whether several nearby matches can identify the difference.

[Tracing the lost neighbors](STAGES.md) separated 13 failed motion checks from seven losses of window support and six same-clock failures. [Alternating colors](STAGES.md#when-opposite-changes-cancel) exposed false matches missed by flat-patch tests.

[Changing one picture](RIVALS.md#did-the-missing-picture-itself-change) reproduced 26 missing matches on neighbors with identical pixels and timestamps. [Targeted safety checks](RIVALS.md#challenge-the-survivors) exposed six wrong additions in an experimental retry.

[Short gaps in the fixed benchmark](HOLES.md) show why the two phases of an interlaced sequence matter. [Gray-plane comparisons](PIXELS.md) explain the difference between native and browser maps and test changes at real gaps.

[Actual first-pass maps](FIRST.md) separate missing pictures from ambiguous repeats and wrong edit boundaries. The short-gap proposals failed independent controls. Three altered inputs produced byte-identical encoded files.

## What passed

Chrome 159, desktop WebKit 26.5 and Firefox 153 on the same Mac each decoded the following **1,680 numbered pictures** with the expected picture number and timestamp. The same files were used across engines. Excerpts overlap their parent files. Times use half-open intervals.

| Generated H.264 source | Whole clip | First 4 s | 8.5 to 11 s | Packets fed to decode the latter window |
| --- | ---: | ---: | ---: | ---: |
| 30 fps MOV, 24 seconds | 720/720 | 120/120 | 75/75 | 90 |
| 60000/1001 fps MP4 with AAC | 720/720 | 240/240 | 150/150 | 180 |
| Variable spacing, one extra tick every six pictures | 240/240 | 83/83 | 52/52 | 107 |

* Ten bars encode a number in the original pixels. The test sorts FFprobe times and checks the number at each decoded timestamp. It also compares each sample's byte offset, length, key flag and presentation time against FFprobe. Ordered timestamps alone would miss a repeated or substituted picture.
* Three more files reuse the first 60 pictures with 90°, 180° and 270° display rotations. FFmpeg auto-rotation and the browser both returned the correct 60 markers on all three. These are 180 orientation checks on repeated material.
* For the edit check, FFmpeg removed zero-based picture 15 from a separate 48-picture sequence at 24 fps. Two different audio tones accompany the 48 and 47 picture versions. The browser used the [Beta 6 packer and WebAssembly matcher](https://github.com/groovybits/videobench/tree/c2629dee1ea00d7d1cc00afb63e7df804eb448a1/lab/videobench) on the direct decode. **All 47 pairs** were correct in both input orders on each browser. The released Rust CLI and Rust-backed FFmpeg filter also returned 47/47 in both orders. The native check verifies distances and hashes each output against its original decoded YUV picture, 94 output pictures per order. The test does not require browser RGB distances to equal native YUV distances. Sound never proposes a match here.
* A separate cancellation after picture three produced no completed batch. A fresh seek returned all 75 requested pictures. Each engine declined a fragmented file, a 45° transform, a delayed edit list and two truncated files.

These are generated controls outside the fixed 386 comparisons. No change to native coverage is claimed. This code is a test fixture, separate from the public player.

## How it works and where it stops

The reader walks the sample tables in decode order, accounts for composition time and a single media start edit, and starts at the preceding sync sample. It feeds the required packets through the last needed decode index. A reordered reference may fall outside the requested presentation interval. Only pictures inside that interval are returned. The run fails if the returned timestamps are out of order, incomplete or duplicated.

Each VideoFrame is closed after reading the marker or making a thumbnail. At most 24 packets await a closed frame. This counts outstanding work, not the decoder's internal memory. The reader caps the fixture file at 256 MiB, the movie box at 8 MiB, the sample table at 65,536 pictures and the selected window at 4,096. No large-clip performance guarantee follows. The reader is deliberately narrow. It expects FFmpeg-generated ordinary AVC with one video track and one media payload. It is unsuitable for untrusted uploads. Complex edits, fragmented transport, other codecs, HDR, physical iPhone Safari, long-running memory pressure and live input require separate validation.

## Reproduce

Use FFmpeg and FFprobe 9.0.1 with libx264, AAC, drawbox and extractplanes, Python 3, Node 24 and Playwright 1.62.1 with Chromium, WebKit and Firefox. Use a Chrome executable with AVC support for the Chromium run. Each launch uses an isolated test page. The harness intercepts requests, serves test files from disk and rejects unexpected destinations. Generated media are removed when the run finishes.

Extract the [VideoBench Beta 6 archive](https://github.com/groovybits/videobench/releases/tag/suite-v0.2.0-beta.6) and follow its [native build instructions](https://github.com/groovybits/videobench/blob/suite-v0.2.0-beta.6/RELEASE.md). Use the pinned Rust core and filter revisions. Put their executables in one folder named by NATIVE_BUILD as framealign and ffmpeg. From this directory run

```sh
CHROME_PATH="/path/to/chrome" NATIVE_BUILD="/path/to/paired-build" \
  node prove.cjs /path/to/extracted/videobench > local-results.json
```

Omit NATIVE_BUILD for the browser-only checks. Append one or more of chromium, webkit and firefox to select engines. The JSON contains measurements for completed runs. Versions, packet sizes, key positions and outstanding packet counts may vary with the encoder and host. The assertions compare against each newly generated file, including its actual time base.

## Cancel and retry a seek

The table records the original four interruption trials. [Historical results](cancellation.json) · [Expanded seven-trial test](OUTPUT.md#a-cancelled-job-could-wait-for-a-read). Run `node cancel.cjs` for the expanded test.

The test generates a 130-second AVC file at 30 fps. A keyframe every 480 pictures forces the decoder to read much earlier pictures before it reaches the requested 125–128 s interval. The test interrupts a packet read during that lead-in, stops after 37 selected pictures, cancels a pending flush and throws while reading the 19th picture. Each interruption is followed by a new seek. The test reads the picture numbers from pixels and checks their times against FFprobe after decoding.

| Desktop browser | Successful retries | Correct pictures per retry | Closed decoders | Closed output frames |
| --- | ---: | ---: | ---: | ---: |
| Chrome 159 | 4/4 | 90/90 | 8/8 | 3,538/3,538 |
| WebKit 26.5 | 4/4 | 90/90 | 8/8 | 3,538/3,538 |
| Firefox 153 | 4/4 | 90/90 | 8/8 | 3,498/3,498 |

The number of outputs before cancellation can change with scheduling. Each delivered frame must close. No callback reached the picture reader after cancellation in this run. These checks cover JavaScript-visible objects during the trials. They cannot establish hardware buffer use or physical iPhone behavior.
