# VideoBench cadence trial

This directory is an isolated build and benchmark. The source checkout, hosting files and installed executables remain untouched. The trial borrows just the `rate_repeat.rs` recovery pass and runs it after VideoBench's existing matcher. Its native replay executable is built from the browser snapshot. The parent experiment runs the distinct standalone and FFmpeg builds.

## Reproduce offline

Run from a clean scratch directory containing these scripts, with the sibling controls.py from the parent experiment. Point `VIDEOBENCH` to the local repository and `PASS` to the shared Rust source. The original environment used Rust 1.100.1 with wasm32-unknown-unknown, Node 24, Playwright, Chrome, FFmpeg 9.0.1 with libx264 and Python 3. Set `CHROME_PATH` for a system Chrome with MP4 decoding and set `NODE_PATH` if Playwright lives outside the project. The repository fixture intercepts requests, supplies local files and blocks unexpected traffic.

```sh
git -C "$VIDEOBENCH" archive d2a0bda30742b38c349b50683fd8cc2f81bdd54c -- matcher tests/ui lab package.json | tar -xf -
# If using a standalone Rust wasm target, set TARGET_SYSROOT first.
sh build-trial.sh
python3 -B run-capture.py
node tests/ui/capture.cjs
node replay.mjs base
python3 -B controls-capture.py
sh build-trial.sh "$PASS"
TRIAL=trial node tests/ui/capture.cjs
node matcher/test.mjs "$PWD/trial-native" "$PWD/lab/videobench/engine"
node replay.mjs
node controls.mjs
```

The unmodified WASM must match the shipped bytes before substituting the trial. A fresh source archive includes the shipped engine. The helper saves this engine separately so another baseline build restores it. The local standalone Rust target was extracted from a verified 1.100.1 target archive with SHA-256 `8021de8ffd8f11cd1f745fc9ea3cb3f48f6f4de453684aea7fd6e6d75c37a1f1`.

## Interpretation

* The browser test runs a two-second 24 fps testsrc2 encode and its 30 fps conversion in both directions. Independent frame checksums before the second lossy encode establish source identity. Each source picture scores once. Either valid repeated delivery can represent the source.
* The capture probe is derived from upstream conversion.cjs and copies the tiny Y/Cb/Cr thumbnails and timestamps fed to the worker. Each .bin is two little-endian 32-bit counts, then one unsigned 32-bit timestamp in microseconds per frame, then 3,072 bytes per frame in deck order. Each .json records the accepted zero-based index pairs and the source index for every 30 fps frame. A .csv is the corresponding UI export.
* replay.mjs checks identical baseline and candidate browser inputs, exact pair preservation, no wrong identity, exact map transposition, strict monotonicity, browser agreement and parity of all six fields returned by native and WASM. The browser classification of an extra sample is only proof of a repeat when the decoded images are byte-identical. Lossy copies may appear as inserts or skips. Counts are in evidence.json.
* controls-capture.py regenerates interventions from the parent synthetic control script. It captures every control once in Chrome. controls.mjs replays both orders by swapping the deck buffers before calling WASM and native for each build. Controls use explicit truth from before compression. Their totals in controls-evidence.json count directions separately. They test this pattern family and do not estimate field accuracy.
* The final clock controls in controls.mjs modify timestamps on the exact same captured pixels. Fractional frame rates and distinct origins retain the clean gain. Equal rates, a non-increasing timestamp and unstable steps must retain only the original matches. These controls reuse the same encoded clips.
